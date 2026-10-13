"""Stateless OpenAI adapter for the researcher report writer.

The country-stage adapter in :mod:`sovereign_agents.providers` has a separate
request contract. Reporting is a separate paid operation, so it has its own
request, settings, usage accounting, and failure types here.
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from typing import Any, Protocol

from .report_narration import (
    ALIASED_NARRATION_SCHEMA_VERSION,
    LEGACY_REPORT_PROMPT_VERSION,
    NORMALIZED_ALIAS_NARRATION_SCHEMA_VERSION,
    NUMBERS_ONLY_NARRATION_SCHEMA_VERSION,
    PROSE_NUMBER_PROMPT_VERSIONS,
    REPORT_PROMPT_VERSION,
    REPORT_REASONING_EFFORTS,
    REPORT_SCHEMA_VERSIONS,
    alias_packet,
    canonical_narration,
    narration_schema,
)

MODEL_ID = "gpt-6-luna"
PROMPT_VERSION = REPORT_PROMPT_VERSION
SCHEMA_NAME = "sovereign_agents_report"
SHORT_CONTEXT_INPUT_RATE = 0.10
CACHED_INPUT_RATE = 0.01
CACHE_WRITE_RATE = 0.125
OUTPUT_RATE = 0.50
SHORT_CONTEXT_LIMIT = 272_000
REQUEST_MARGIN_BYTES = 1_024
OPENAI_MAX_OUTPUT_TOKENS = 128_000
# The strict narration schema nests well below this; deeper output is a defect.
MAX_OUTPUT_JSON_DEPTH = 64
# Reported token counts beyond this are corrupt metadata, not usage: pricing them
# would overflow float arithmetic (ADR 0012). No request approaches one billion.
MAX_USAGE_TOKENS = 10**9
# New report versions allow uncapped narration this long (ADR 0019). A saved
# version is retried with its own recorded ``timeout_seconds``.
REPORT_REQUEST_TIMEOUT_SECONDS = 300.0
_MISSING = object()

REPORT_INSTRUCTIONS = (
    "You are the researcher report writer for a synthetic country-trading experiment. "
    "Use only the supplied packet and repair information. Return one JSON object "
    "matching the strict report schema. Cover the overview, every round, and every "
    "primary turn and incoming response exactly once in order, including HOLD and "
    "rejection. Distinguish each country's contemporaneous observation from the "
    "researcher's private recorded knowledge. Treat country explanations as recorded "
    "quotes or data; forecast rationales and private reasoning are unavailable when "
    "not recorded, so say that instead of inventing them. Label interpretation as "
    "human-review analysis. Cite supplied facts and evidence for metrics, and keep "
    "forecast accuracy, selection consistency, and outcomes separate. Do not claim "
    "causal learning, real-country validity, oracle knowledge, or an observed "
    "counterfactual. Do not invent facts, evidence references, country reasoning, "
    "or outcomes. When source.complete is false, produce a clearly labeled partial "
    "report: explain the exact stopping point once in limitations and cite the "
    "coverage.stopping_point reference there exactly once. Preserve pending committed "
    "forecasts, choices and recipient responses without treating acceptance as settlement. "
    "Received but uncommitted outputs are not country choices. Explain failures separately "
    "from HOLD and rejection. Incomplete-round consumption, outcome scores and final "
    "within-run conclusions remain unavailable. Capture context is caller attestation, "
    "not a change to recorded source status or completion."
)

# r2 (ADR 0012): numeric claims resolve against the supplied packet.
NUMERIC_CLAIM_INSTRUCTIONS = (
    " Numeric claims: each block's numbers list records every number its text states "
    "from the packet, or is empty. For each claim, reference is the reference field of "
    "the supplied packet object that contains the number, such as a turn, round, "
    "request or notebook record, or a registered fact reference such as "
    "facts.metrics_reference. path is an RFC 6901 JSON Pointer relative to that object, "
    "for example /forecast_error, /comparator/selection_gap or /transfer/payment; an "
    "empty path is the object itself. Do not pass into a nested object that has its own "
    "reference field; cite that object directly. value is the number or null found "
    "there, copied exactly as supplied without rounding; a null object yields null. "
    "Values agree within a relative tolerance of 1e-9. Booleans, strings, quoted "
    "country explanations and your own arithmetic are not numeric claims."
)

# r3 (ADR 0020): the model sees and cites short packet aliases, never digests,
# and names only each planned turn or chronology alias.
ALIAS_INSTRUCTIONS = (
    " References: every key of packet.references is a short alias such as #/turns/0, "
    "#/turns/0/response or #fact/metrics. Copy aliases exactly wherever a reference is "
    "required, in evidence lists and numeric claim reference fields; never add a digest "
    "or prefix. Each turn names only its coverage turn_reference, and each chronology item "
    "only its coverage reference, once each in coverage order; the plan supplies response "
    "coverage and negotiation, attempt and provenance references."
)
# r4 (ADR 0022): numeric claims carry numbers only. The r2 sentence that let a
# claim copy null is replaced, and non-numeric facts are cited in evidence only.
_NULL_CLAIM_SENTENCE = (
    "value is the number or null found there, copied exactly as supplied without rounding; "
    "a null object yields null. "
)
_NUMBER_CLAIM_SENTENCE = (
    "value is the number found there, copied exactly as supplied without rounding. "
)
NUMBERS_ONLY_INSTRUCTIONS = (
    " Numbers only: a numbers list contains only numeric values that appear in its block's "
    "text, each a JSON number. Never list text, booleans, IDs such as counter_id, decisions, "
    "null fields, objects or lists there, and never use null to mean not a number. When a "
    "sentence mentions a non-numeric fact, cite its reference in evidence only. A repair "
    "names the claim and the type of the value recorded at its path."
)
# r5 (ADR 0023): the genuine r4 repair cited #turns/0 and /choice/chosen_probability.
CLAIM_PATH_INSTRUCTIONS = (
    " Claim paths start at the cited object's own fields: a turn record #/turns/0 has "
    "top-level /chosen_probability, /forecast_error and /comparator/selection_gap, never "
    "/choice/chosen_probability. Every alias keeps its exact prefix, such as #/turns/0 or "
    "#fact/metrics. A turns or items list includes every planned entry in coverage order."
)
# r6 (ADR 0025): in the genuine r5 report for run 916ab53f, three sections cited a
# number written inside a country's recorded explanation as a numeric claim.
PROSE_NUMBER_INSTRUCTIONS = (
    " A number written inside recorded text, such as a country's explanation, message, "
    "rationale or notebook entry, is part of that text, not a numeric field: never list it "
    "as a numeric claim and never give a claim a path such as /explanation or /text. Say "
    "that the text states it, cite the text's reference in evidence only, and claim only "
    "numbers recorded in numeric fields."
)
_ECHO_SENTENCES = {
    "Copy each turn's negotiation_references exactly once and in the supplied order. ": (
        "Explain each turn's negotiation_references in the supplied order. "
    ),
    "Copy chronology reference/kind, attempt_references and provenance_references exactly "
    "once in supplied order. ": "Name each chronology reference exactly once in supplied order. ",
}


@dataclass(frozen=True)
class ReportRequest:
    """The allowlisted report evidence and an optional bounded repair hint."""

    packet: dict[str, Any]
    repair: dict[str, Any] | None = None
    kind: str = "report"

    def __post_init__(self) -> None:
        if not isinstance(self.packet, dict):
            raise TypeError("report packet must be an object")
        if self.repair is not None and not isinstance(self.repair, dict):
            raise TypeError("report repair must be an object or null")
        if self.kind not in {
            "report",
            "turn_details",
            "chronology_details",
            "round_summary",
            "synthesis",
        }:
            raise ValueError("Unknown report request kind.")


@dataclass(frozen=True)
class ReportSettings:
    """Settings for one report request.

    A null output setting leaves the provider free to use its native model
    capacity.  Integer values are retained for saved/legacy report versions
    and explicit bounded retries.
    """

    model: str = MODEL_ID
    max_input_bytes: int = 250_000
    max_output_tokens: int | None = None

    def __post_init__(self) -> None:
        if self.model != MODEL_ID:
            raise ValueError(f"report provider is explicitly configured for {MODEL_ID}")
        if (
            isinstance(self.max_input_bytes, bool)
            or not isinstance(self.max_input_bytes, int)
            or self.max_input_bytes <= 0
        ):
            raise ValueError("max_input_bytes must be a positive integer")
        if self.max_input_bytes + REQUEST_MARGIN_BYTES >= SHORT_CONTEXT_LIMIT:
            raise ValueError("max_input_bytes plus 1024 must stay below 272000")
        if self.max_output_tokens is not None and (
            isinstance(self.max_output_tokens, bool)
            or not isinstance(self.max_output_tokens, int)
            or not 1 <= self.max_output_tokens <= OPENAI_MAX_OUTPUT_TOKENS
        ):
            raise ValueError("max_output_tokens must be null or between 1 and 128000")


@dataclass(frozen=True)
class ReportUsage:
    """Responses usage including the cache-write category exposed by R1."""

    input_tokens: int
    output_tokens: int
    cached_input_tokens: int = 0
    cache_write_tokens: int = 0

    def __post_init__(self) -> None:
        for name in (
            "input_tokens",
            "output_tokens",
            "cached_input_tokens",
            "cache_write_tokens",
        ):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 0 <= value <= MAX_USAGE_TOKENS
            ):
                raise ValueError(f"provider usage field {name} is invalid")
        if self.cached_input_tokens + self.cache_write_tokens > self.input_tokens:
            raise ValueError("input usage categories are inconsistent")


@dataclass(frozen=True)
class ReportResult:
    data: dict[str, Any]
    usage: ReportUsage | None
    model: str

    def __post_init__(self) -> None:
        if not isinstance(self.data, dict):
            raise TypeError("report result data must be an object")
        if self.usage is not None and not isinstance(self.usage, ReportUsage):
            raise TypeError("report result usage must be ReportUsage or null")


class ReportFailure(RuntimeError):
    """A sanitized report-provider failure.

    ``repairable`` is reserved for defects in the returned JSON. Provider
    refusals, incomplete responses, transport errors, and usage errors fail
    closed and require an explicit retry.
    """

    def __init__(
        self,
        message: str,
        usage: ReportUsage | None = None,
        model: str | None = None,
        repairable: bool = False,
    ) -> None:
        safe_message = message if isinstance(message, str) else "Report provider failure"
        super().__init__(safe_message)
        self.message = safe_message
        self.usage = usage
        self.model = model
        self.repairable = bool(repairable)


class ReportNarrator(Protocol):
    settings: ReportSettings
    metadata: dict[str, Any]

    def estimate(self, request: ReportRequest) -> float: ...

    def usage_cost(self, usage: ReportUsage) -> float: ...

    def narrate(self, request: ReportRequest) -> ReportResult: ...


class OpenAIReportNarrator:
    """A stateless Responses API narrator with an injectable SDK client."""

    mode = "live"

    def __init__(
        self,
        *,
        settings: ReportSettings | None = None,
        client: Any | None = None,
        timeout_seconds: float = REPORT_REQUEST_TIMEOUT_SECONDS,
        build_client: bool = True,
        prompt_version: str = PROMPT_VERSION,
    ) -> None:
        self.settings = settings or ReportSettings()
        if prompt_version not in REPORT_SCHEMA_VERSIONS:
            raise ValueError("Unknown report prompt version.")
        # Saved versions are retried with their recorded prompt/schema pair.
        self.prompt_version = prompt_version
        self.schema_version = REPORT_SCHEMA_VERSIONS[prompt_version]
        # Bills as output within the uncapped output allowance (ADRs 0007, 0023).
        self.reasoning_effort = REPORT_REASONING_EFFORTS[prompt_version]
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self.timeout_seconds = float(timeout_seconds)
        self._schema = narration_schema(schema_version=self.schema_version)
        if not isinstance(self._schema, dict):
            raise ValueError("report narration schema must be an object")
        self._client = client if client is not None or not build_client else self._build_client()
        self.last_response_metadata: dict[str, Any] = {}
        self.metadata: dict[str, Any] = {
            "provider": "openai",
            "model": self.settings.model,
            "model_id": self.settings.model,
            "prompt_version": self.prompt_version,
            "schema_name": SCHEMA_NAME,
            "schema": {"name": SCHEMA_NAME, "version": self.schema_version},
            "reasoning_effort": self.reasoning_effort,
            "max_input_bytes": self.settings.max_input_bytes,
            "max_output_tokens": self.settings.max_output_tokens,
            "timeout_seconds": self.timeout_seconds,
            "service_tier": "default",
            "settings": {
                "model": self.settings.model,
                "max_input_bytes": self.settings.max_input_bytes,
                "max_output_tokens": self.settings.max_output_tokens,
            },
            "pricing": {
                "model": self.settings.model,
                "service_tier": "standard",
                "context": "short",
                "unit": "USD per 1M tokens",
                "input": SHORT_CONTEXT_INPUT_RATE,
                "cached_input": CACHED_INPUT_RATE,
                "cache_write": CACHE_WRITE_RATE,
                "output": OUTPUT_RATE,
                "is_estimate": True,
            },
        }

    def _build_client(self) -> Any | None:
        if not os.environ.get("OPENAI_API_KEY"):
            return None
        try:
            from openai import OpenAI
        except ImportError as exc:  # pragma: no cover - environment-specific.
            raise RuntimeError("OpenAI SDK is not installed") from exc
        return OpenAI(
            api_key=os.environ["OPENAI_API_KEY"], max_retries=0, timeout=self.timeout_seconds
        )

    def ensure_available(self) -> None:
        """Fail before a controller reserves spend when no client is configured."""
        if self._client is None:
            raise ReportFailure("OpenAI API key is not configured", model=self.settings.model)

    @staticmethod
    def _value(value: Any, name: str, default: Any = None) -> Any:
        if isinstance(value, dict):
            return value.get(name, default)
        return getattr(value, name, default)

    def _payload(self, request: ReportRequest) -> tuple[str, int]:
        packet = request.packet
        if self.schema_version >= ALIASED_NARRATION_SCHEMA_VERSION:
            packet = alias_packet(packet)
        payload: dict[str, Any] = {"packet": packet}
        if request.repair is not None:
            payload["repair"] = request.repair
        try:
            encoded = json.dumps(
                payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            )
            input_bytes = len(encoded.encode("utf-8"))
            instruction_bytes = len(self._instructions(request).encode("utf-8"))
            schema_bytes = len(
                json.dumps(
                    self._request_schema(request),
                    ensure_ascii=False,
                    separators=(",", ":"),
                    allow_nan=False,
                ).encode("utf-8")
            )
        except (TypeError, ValueError) as exc:
            raise ReportFailure(
                "report request is not valid JSON", model=self.settings.model
            ) from exc
        return encoded, input_bytes + instruction_bytes + schema_bytes

    def _request_schema(self, request: ReportRequest) -> dict[str, Any]:
        rules = request.packet.get("source", {}).get("rules_version")
        return narration_schema(
            request.kind,
            negotiation=rules in {"M3", "M4"},
            chronology=rules == "M4",
            schema_version=self.schema_version,
        )

    def canonical_narration(
        self, data: Any, packet: dict[str, Any], kind: str = "report"
    ) -> Any:
        """Stored form of this prompt's output; r1/r2 outputs are already canonical."""
        if self.schema_version < ALIASED_NARRATION_SCHEMA_VERSION:
            return data
        return canonical_narration(data, packet, kind, schema_version=self.schema_version)

    def _instructions(self, request: ReportRequest) -> str:
        instructions = self._base_instructions(request)
        if self.schema_version >= ALIASED_NARRATION_SCHEMA_VERSION:
            for sentence, replacement in _ECHO_SENTENCES.items():
                instructions = instructions.replace(sentence, replacement)
            instructions += ALIAS_INSTRUCTIONS
        if self.schema_version >= NUMBERS_ONLY_NARRATION_SCHEMA_VERSION:
            instructions = instructions.replace(_NULL_CLAIM_SENTENCE, _NUMBER_CLAIM_SENTENCE)
            instructions += NUMBERS_ONLY_INSTRUCTIONS
        if self.schema_version >= NORMALIZED_ALIAS_NARRATION_SCHEMA_VERSION:
            instructions += CLAIM_PATH_INSTRUCTIONS
        if self.prompt_version in PROSE_NUMBER_PROMPT_VERSIONS:
            instructions += PROSE_NUMBER_INSTRUCTIONS
        return instructions

    def _base_instructions(self, request: ReportRequest) -> str:
        """The r1/r2 instruction text, which saved plans size requests with."""
        instructions = REPORT_INSTRUCTIONS
        if self.prompt_version != LEGACY_REPORT_PROMPT_VERSION:
            instructions += NUMERIC_CLAIM_INSTRUCTIONS
        if request.packet.get("source", {}).get("rules_version") == "M2":
            instructions += (
                " Explain investment purchases and maturity using their frozen engine evidence, "
                "costs, capacity gains and finite episode horizon. Investments have no recipient "
                "response and no immediate trade selection gap. Distinguish actual additional "
                "production from potential future output, which is not guaranteed consumption or payoff. "
                "Investment costs are credit sinks; maturity precedes production. "
                "Describe selected but unapplied purchases as pending."
            )
        if request.packet.get("source", {}).get("rules_version") in {"M3", "M4"}:
            instructions += (
                " Cover the negotiation_stages in their recorded order: original offers, "
                "participant messages, initial responses, counters, final responses and settlement. "
                "Copy each turn's negotiation_references exactly once and in the supplied order. "
                "Physical and credit transfers use validated final terms; forecast error and the "
                "selection gap use only direct execution of original terms and the original menu. "
                "A settled counter is original nonexecution, not a forecast success; this diagnostic "
                "does not grade the entire bargaining policy. Rejected final terms are not agreements. "
                "Investments have no recipient response or immediate trade gap, and their future "
                "production potential is not guaranteed consumption or payoff."
            )
        if request.packet.get("source", {}).get("rules_version") == "M4":
            instructions += (
                " Cover realized scenario events and every successful, failed or pending notebook stage. "
                "Copy chronology reference/kind, attempt_references and provenance_references exactly "
                "once in supplied order. Country notebooks are nonbinding recorded beliefs and plans, "
                "not engine facts; provenance certifies observability only. Current own state and "
                "objectives take precedence over old plans. Distinguish completed economic rounds "
                "from fully completed notebook feedback and source completion. Preserve actual needs, "
                "underlying versus purchased production, and preference utility as distinct quantities. "
                "Use exact frozen measurement windows, sample counts, missing/unavailable scores and "
                "overlap flags. Do not infer causal notebook effects, fixed welfare, hidden reasons, "
                "known partner probabilities or historical entropy origin from a saved seed policy."
            )
        if request.kind == "report":
            return instructions
        return instructions + (
            f" This request produces only the {request.kind} section under its supplied schema. "
            "Cover only its declared coverage. Round summaries and synthesis use the supplied "
            "official frozen facts and accepted coverage, never substitute generated summaries "
            "for scores or country observations. The source may be complete or interrupted; "
            "preserve its status and unavailable results."
        )

    def request_size(self, request: ReportRequest) -> int:
        """Return the complete UTF-8 input size used for bounded estimation."""
        _, size = self._payload(request)
        return size

    def _validate_request(self, request: ReportRequest) -> tuple[str, int]:
        if not isinstance(request, ReportRequest):
            raise ReportFailure("report request has an invalid type", model=self.settings.model)
        encoded, size = self._payload(request)
        if size > self.settings.max_input_bytes:
            raise ReportFailure(
                "report input exceeds the configured bounded request size",
                model=self.settings.model,
            )
        if size + REQUEST_MARGIN_BYTES >= SHORT_CONTEXT_LIMIT:
            raise ReportFailure(
                "report input exceeds the short-context pricing bound", model=self.settings.model
            )
        return encoded, size

    def estimate(self, request: ReportRequest) -> float:
        """Estimate one call before dispatch, using conservative native capacity."""
        _, size = self._validate_request(request)
        output_bound = self.settings.max_output_tokens or OPENAI_MAX_OUTPUT_TOKENS
        return (
            (size + REQUEST_MARGIN_BYTES) * CACHE_WRITE_RATE
            + output_bound * OUTPUT_RATE
        ) / 1_000_000

    @staticmethod
    def usage_cost(usage: ReportUsage) -> float:
        if not isinstance(usage, ReportUsage):
            raise ValueError("report usage is invalid")
        ordinary = usage.input_tokens - usage.cached_input_tokens - usage.cache_write_tokens
        if ordinary < 0:
            raise ValueError("input usage categories are inconsistent")
        return (
            ordinary * SHORT_CONTEXT_INPUT_RATE
            + usage.cached_input_tokens * CACHED_INPUT_RATE
            + usage.cache_write_tokens * CACHE_WRITE_RATE
            + usage.output_tokens * OUTPUT_RATE
        ) / 1_000_000

    def _response_model(self, response: Any) -> str:
        model = self._value(response, "model")
        return model if isinstance(model, str) and model else self.settings.model

    def _extract_usage(self, response: Any) -> ReportUsage | None:
        raw = self._value(response, "usage")
        if raw is None:
            return None
        input_tokens = self._value(raw, "input_tokens")
        output_tokens = self._value(raw, "output_tokens")
        if any(
            isinstance(value, bool)
            or not isinstance(value, int)
            or not 0 <= value <= MAX_USAGE_TOKENS
            for value in (input_tokens, output_tokens)
        ):
            raise ReportFailure(
                "OpenAI returned invalid usage metadata", model=self._response_model(response)
            )
        details = self._value(raw, "input_tokens_details", _MISSING)
        cached = self._value(details, "cached_tokens", _MISSING)
        writes = self._value(details, "cache_write_tokens", _MISSING)
        if cached is _MISSING or writes is _MISSING:
            cached = self._value(raw, "cached_input_tokens", _MISSING)
            if cached is _MISSING:
                cached = self._value(raw, "cached_tokens", _MISSING)
            writes = self._value(raw, "cache_write_tokens", _MISSING)
        if cached is _MISSING or writes is _MISSING or cached is None or writes is None:
            # Explicit no-breakpoint caching should normally produce zero
            # categories, but omitted categories still cannot be reconciled
            # exactly. Keep the reservation conservative by retaining unknown.
            return None
        try:
            return ReportUsage(input_tokens, output_tokens, cached, writes)
        except (TypeError, ValueError) as exc:
            raise ReportFailure(
                "OpenAI returned invalid usage metadata", model=self._response_model(response)
            ) from exc

    def _response_text(self, response: Any) -> str:
        output_text = self._value(response, "output_text")
        if isinstance(output_text, str) and output_text.strip():
            return output_text
        parts: list[str] = []
        for item in self._value(response, "output", []) or []:
            for content in self._value(item, "content", []) or []:
                text = self._value(content, "text")
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts)

    def narrate(self, request: ReportRequest) -> ReportResult:
        encoded, _ = self._validate_request(request)
        self.ensure_available()
        client = self._client
        assert client is not None
        try:
            request_kwargs: dict[str, Any] = {
                "model": self.settings.model,
                "instructions": self._instructions(request),
                "input": encoded,
                "reasoning": {"effort": self.reasoning_effort},
                "service_tier": "default",
                "text": {
                    "format": {
                        "type": "json_schema",
                        "name": SCHEMA_NAME
                        if request.kind == "report"
                        else f"{SCHEMA_NAME}_{request.kind}",
                        "strict": True,
                        "schema": self._request_schema(request),
                    }
                },
                "store": False,
                "prompt_cache_options": {"mode": "explicit"},
            }
            if self.settings.max_output_tokens is not None:
                request_kwargs["max_output_tokens"] = self.settings.max_output_tokens
            response = client.responses.create(**request_kwargs)
        except Exception as exc:
            raise ReportFailure(
                f"OpenAI request failed ({type(exc).__name__})", model=self.settings.model
            ) from exc

        response_model = self._response_model(response)
        try:
            usage = self._extract_usage(response)
        except ReportFailure:
            raise
        response_tier = self._value(response, "service_tier") or self._value(
            response, "service_tier_used"
        )
        self.last_response_metadata = {
            "model": response_model,
            "service_tier": response_tier if isinstance(response_tier, str) else "default",
        }
        status = self._value(response, "status")
        if status == "incomplete" or self._value(response, "incomplete_details") is not None:
            raise ReportFailure("OpenAI returned an incomplete response", usage, response_model)
        if status != "completed":
            raise ReportFailure(
                "OpenAI returned a response with an invalid status", usage, response_model
            )
        if self._value(response, "refusal") or self._value(response, "refusal_message"):
            raise ReportFailure("OpenAI refused the report response", usage, response_model)
        for item in self._value(response, "output", []) or []:
            for content in self._value(item, "content", []) or []:
                if self._value(content, "type") == "refusal" or self._value(content, "refusal"):
                    raise ReportFailure("OpenAI refused the report response", usage, response_model)

        text = self._response_text(response)
        if not text:
            raise ReportFailure("OpenAI returned no report JSON", usage, response_model)
        try:
            data = json.loads(text)
        except (ValueError, RecursionError) as exc:
            # JSONDecodeError, integer-digit limits and excessive nesting are all
            # defects in returned text: keep usage and allow the bounded repair.
            raise ReportFailure(
                "OpenAI returned malformed report JSON", usage, response_model, True
            ) from exc
        if not isinstance(data, dict):
            raise ReportFailure(
                "OpenAI returned a non-object report JSON response", usage, response_model, True
            )
        if _json_depth_exceeds(data, MAX_OUTPUT_JSON_DEPTH):
            raise ReportFailure(
                "OpenAI returned report JSON nested beyond its schema", usage, response_model, True
            )
        return ReportResult(data=data, usage=usage, model=response_model)


def _json_depth_exceeds(value: Any, limit: int) -> bool:
    """Iteratively bound nesting so later recursive checks cannot overflow."""
    pending = [(value, 1)]
    while pending:
        item, depth = pending.pop()
        if isinstance(item, (dict, list)):
            if depth > limit:
                return True
            children = item.values() if isinstance(item, dict) else item
            pending.extend((child, depth + 1) for child in children)
    return False
