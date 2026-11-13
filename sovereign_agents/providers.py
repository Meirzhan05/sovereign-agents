"""Model adapters and usage pricing for the Sovereign Agents demo."""

from __future__ import annotations

import json
import math
import os
from typing import Any

from .contracts import ModelFailure, ModelResult, Usage
from .message_policy import MESSAGE_POLICY_VERSION, validate_message_result
from .recovery import classify_provider_exception
from .versions import (
    M4_PROMPT_KEYS,
    M4_SCHEMA_VERSIONS,
    NOTEBOOK_SCHEMA_VERSIONS,
    PROMPT_VERSIONS,
    REAL_WORLD_SCHEMA_VERSIONS,
    SUPPORTED_SCHEMA_VERSIONS,
    WORLD_SCHEMA_VERSIONS,
)

INSTRUCTIONS_TEMPLATES = {
    rules: (
        f"You are a country agent in a synthetic {experiment}. "
        "Return only the requested JSON object. Keep explanations short. "
        "You are answering the {stage} stage."
    )
    for rules, experiment in {
        "v1": "energy-trading experiment",
        "M1": "food-and-energy trading experiment",
        "M2": "food-and-energy trading and domestic-development experiment",
        "M3": "food-and-energy trading, domestic-development and bounded-negotiation experiment",
        "M4": "food-and-energy trading, domestic-development and bounded-negotiation experiment under changing-conditions contracts",
    }.items()
}


NOTEBOOK_INSTRUCTION_SUFFIXES = {
    7: (
        " Revise a private strategy notebook only at revise_notebook stages. "
        "Its beliefs and plans are nonbinding; current state and legal rules take precedence. "
        "Use only supplied observable evidence IDs and at most 200 words across its prose."
    ),
    8: (
        " Revise a private strategy notebook only at revise_notebook stages, after each completed interaction "
        "and after each own round-end consumption/shortage outcome. "
        "Its beliefs and plans are nonbinding; current state and legal rules take precedence. "
        "Use only supplied observable evidence IDs and at most 200 words across its prose."
    ),
}
# Version 9 keeps the version 8 notebook contract; its world changes live in observations.
NOTEBOOK_INSTRUCTION_SUFFIXES[9] = NOTEBOOK_INSTRUCTION_SUFFIXES[8]
# Version 10 (ADR 0040): commodity phases, and notebooks revised once per phase.
NOTEBOOK_INSTRUCTION_SUFFIXES[10] = (
    " Each round has one phase per commodity, then a domestic phase. In a commodity phase you may "
    "make one offer to each partner; an offer earns another slot and HOLD ends your phase. "
    "Revise a private strategy notebook only at revise_notebook stages, after each phase in which "
    "you took part and after each own round-end consumption/shortage outcome. "
    "Its beliefs and plans are nonbinding; current state and legal rules take precedence. "
    "Use only supplied observable evidence IDs and at most 200 words across its prose."
)
# Version 9 only (prompt ``m4-world-2026-10-26``, rulebook E1): the instruction
# matches the observation notice that the countries are real and only the
# world's quantities, prices and rules are simplified. Versions 1-8 keep theirs.
WORLD_INSTRUCTIONS_TEMPLATE = (
    "You are the agent of a real country in a simplified food-and-energy trading, "
    "domestic-development and bounded-negotiation world under changing-conditions contracts; "
    "its quantities, prices and rules are synthetic values, not real statistics. "
    "Return only the requested JSON object. Keep explanations short. "
    "You are answering the {stage} stage."
)

# Version 11 (Milestone 6, prompt ``m4-real-world-2026-11-13``): the commodity
# phases in real units with a price band (ADR 0041). The rule sentence itself
# lives in the observation; the instruction names the world and the reply shape.
# Since PR 6 the instruction leaves the data's origin to each request's notice: a
# test world (illustrative values) or a world-inputs file (published statistics).
REAL_WORLD_INSTRUCTIONS_TEMPLATE = (
    "You are the agent of a real country in a simplified trading and bounded-negotiation world of "
    "crude oil, natural gas, soybeans and wheat, in real units and million US dollars; "
    "each request's data notice says whether its quantities and prices are illustrative "
    "test values or published statistics. "
    "Return only the requested JSON object. Keep explanations short. "
    "You are answering the {stage} stage."
)
NOTEBOOK_INSTRUCTION_SUFFIXES[11] = (
    " Each round is one month with one phase per commodity. In a commodity phase you may make one "
    "offer to each partner, naming a partner, direction, size and price point; an offer earns "
    "another slot and HOLD ends your phase. After the commodity phases, a market stage lets you "
    "buy or sell at the world market in whole steps. "
    "Revise a private strategy notebook only at revise_notebook stages, after each phase in which "
    "you took part and after each own round-end consumption/shortage outcome. "
    "Its beliefs and plans are nonbinding; current state and legal rules take precedence. "
    "Use only supplied observable evidence IDs and at most 200 words across its prose."
)

_SAFE_INCOMPLETE_REASONS = frozenset({"max_output_tokens", "content_filter"})
_SAFE_PARSE_REASONS = frozenset({"json_decode_error", "invalid_numeric_constant"})
OPENAI_MAX_OUTPUT_TOKENS = 128_000
OPENAI_MAX_INPUT_TOKENS = 922_000
SHORT_CONTEXT_INPUT_LIMIT = 272_000
LONG_CONTEXT_INPUT_MULTIPLIER = 2.0
LONG_CONTEXT_OUTPUT_MULTIPLIER = 1.5
# Uncapped responses (ADR 0007), notebook revisions in particular, regularly
# take longer than the former 30 s client timeout. New runs use this value and
# resumed runs record a transition to it at a request boundary (ADR 0019).
COUNTRY_REQUEST_TIMEOUT_SECONDS = 300.0
# A recorded timeout transition may not name a target above one hour: the replay
# validator and a rebuilt adapter reject larger values as corrupt (ADR 0019).
MAX_REQUEST_TIMEOUT_SECONDS = 3600.0
_NO_STAGE: Any = object()


def _instructions_template(rules: str, contract_version: int | None) -> str:
    suffix = (
        NOTEBOOK_INSTRUCTION_SUFFIXES.get(contract_version, "")
        if contract_version is not None
        else ""
    )
    base = (
        REAL_WORLD_INSTRUCTIONS_TEMPLATE
        if rules == "M4" and contract_version == 11
        else WORLD_INSTRUCTIONS_TEMPLATE
        if rules == "M4" and contract_version in WORLD_SCHEMA_VERSIONS
        else INSTRUCTIONS_TEMPLATES[rules]
    )
    return base + suffix


def _render_instructions(
    rules: str,
    contract_version: int | None,
    stage: str,
    *,
    require_speech: bool = False,
) -> str:
    rendered = _instructions_template(rules, contract_version)
    if require_speech and rules in {"M3", "M4"} and stage in {"select", "respond"}:
        rendered += (
            " For this partner-facing trade exchange, include a concise message directed to the "
            "other country of at most 280 characters with non-whitespace text. Keep explanations "
            "private and separate; only HOLD and domestic investment choices use an empty message."
        )
    return rendered


def _positive_seconds(value: Any) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
        and value > 0
    )


def _valid_timeout_transition(transition: Any, baseline: Any) -> bool:
    """Check a recorded ``{"from", "to", "starting_request_index"}`` timeout change.

    The transition may only lengthen the recorded baseline timeout, up to
    ``MAX_REQUEST_TIMEOUT_SECONDS`` (ADR 0019).
    """
    return (
        isinstance(transition, dict)
        and set(transition) == {"from", "to", "starting_request_index"}
        and _positive_seconds(transition.get("from"))
        and _positive_seconds(transition.get("to"))
        and _positive_seconds(baseline)
        and transition["from"] == baseline
        and transition["to"] > transition["from"]
        and transition["to"] <= MAX_REQUEST_TIMEOUT_SECONDS
        and not isinstance(transition.get("starting_request_index"), bool)
        and isinstance(transition.get("starting_request_index"), int)
    )


class OpenAIAdapter:
    """A stateless Responses API adapter using strict JSON schema output.

    The client is injectable so normal tests never touch the network.  A live
    adapter makes one fresh request for each stage and never retains a provider
    conversation, which keeps hidden researcher state outside model input.
    """

    mode = "live"
    prompt_version = "v1-autonomous-2026-10-07"

    def __init__(
        self,
        *,
        client: Any | None = None,
        model_id: str = "gpt-6-luna",
        timeout_seconds: float = COUNTRY_REQUEST_TIMEOUT_SECONDS,
        max_output_tokens: int | None = None,
        max_input_bytes: int | None = None,
        max_input_chars: int | None = None,
        require_speech: bool | None = None,
        input_rate_per_million: float = 0.10,
        cached_input_rate_per_million: float = 0.01,
        cache_write_rate_per_million: float = 0.125,
        output_rate_per_million: float = 0.50,
        rules_version: str = "v1",
        contract_version: int | None = None,
        build_client: bool = True,
    ) -> None:
        if model_id != "gpt-6-luna":
            raise ValueError("provider is explicitly configured for gpt-6-luna")
        if rules_version not in PROMPT_VERSIONS:
            raise ValueError("unsupported economic rules version")
        self.rules_version = rules_version
        if contract_version is not None and (type(contract_version) is not int or contract_version not in M4_SCHEMA_VERSIONS or rules_version != "M4"):
            raise ValueError("M4 contract version must be 5, 6, 7, 8, 9 or 10")
        self.contract_version = contract_version
        if require_speech is not None and type(require_speech) is not bool:
            raise ValueError("require_speech must be a boolean or None")
        self.require_speech = rules_version in {"M3", "M4"} if require_speech is None else require_speech
        self.bilateral_message_policy_version = (
            MESSAGE_POLICY_VERSION if self.require_speech and rules_version in {"M3", "M4"} else None
        )
        prompt_key = M4_PROMPT_KEYS[contract_version] if contract_version is not None else rules_version
        self.prompt_version = PROMPT_VERSIONS[prompt_key]
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if max_output_tokens is not None and (
            isinstance(max_output_tokens, bool)
            or not isinstance(max_output_tokens, int)
            or max_output_tokens <= 0
            or max_output_tokens > OPENAI_MAX_OUTPUT_TOKENS
        ):
            raise ValueError("max_output_tokens must be between 1 and 128000")
        for name, value in (("max_input_bytes", max_input_bytes), ("max_input_chars", max_input_chars)):
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or value <= 0
            ):
                raise ValueError(f"{name} must be a positive integer or None")
        if max_input_chars is not None:
            if max_input_bytes is not None and max_input_bytes != max_input_chars:
                raise ValueError("specify only one input-size bound")
            max_input_bytes = max_input_chars
        self.model_id = model_id
        self.timeout_seconds = float(timeout_seconds)
        self.max_output_tokens = max_output_tokens
        self.max_input_bytes = max_input_bytes
        self.max_input_chars = max_input_bytes  # compatibility alias for callers from the bootstrap
        self.input_rate_per_million = float(input_rate_per_million)
        self.cached_input_rate_per_million = float(cached_input_rate_per_million)
        self.cache_write_rate_per_million = float(cache_write_rate_per_million)
        self.output_rate_per_million = float(output_rate_per_million)
        for rate in (
            self.input_rate_per_million,
            self.cached_input_rate_per_million,
            self.cache_write_rate_per_million,
            self.output_rate_per_million,
        ):
            if not math.isfinite(rate) or rate < 0:
                raise ValueError("pricing rates must be finite and non-negative")
        # OpenAI standard short-context rates, documented as estimates for
        # accounting. Cache writes are charged at their own rate when the
        # response reports them; a response that omits the category leaves
        # its usage unknown rather than guessing.
        self.pricing = {
            "model": self.model_id,
            "service_tier": "standard",
            "context": "short",
            "unit": "USD per 1M tokens",
            "input": self.input_rate_per_million,
            "cached_input": self.cached_input_rate_per_million,
            "cache_write": self.cache_write_rate_per_million,
            "output": self.output_rate_per_million,
            "is_estimate": True,
        }
        self.pricing_policy = {
            "short_context_input_limit_tokens": SHORT_CONTEXT_INPUT_LIMIT,
            "long_context_input_multiplier": LONG_CONTEXT_INPUT_MULTIPLIER,
            "long_context_output_multiplier": LONG_CONTEXT_OUTPUT_MULTIPLIER,
            "native_max_input_tokens": OPENAI_MAX_INPUT_TOKENS,
        }
        self.instructions_template = _instructions_template(rules_version, contract_version)
        self.metadata: dict[str, Any] = {
            "provider": "openai",
            "model_id": self.model_id,
            "prompt_version": self.prompt_version,
            "reasoning_effort": "none",
            "max_output_tokens": self.max_output_tokens,
            "max_input_bytes": self.max_input_bytes,
            "timeout_seconds": self.timeout_seconds,
            "service_tier": "default",
            "pricing": dict(self.pricing),
            "pricing_policy": dict(self.pricing_policy),
            "instructions_template": self.instructions_template,
        }
        self.last_response_metadata: dict[str, Any] = {}
        self._client = client if client is not None or not build_client else self._build_client()

    @classmethod
    def from_retained_session(
        cls,
        snapshot: dict[str, Any],
        previous: Any,
        *,
        remove_output_limit: bool = False,
        remove_input_limit: bool = False,
        upgrade_bilateral_message_policy: bool = False,
    ) -> "OpenAIAdapter":
        """Refresh retained adapter code while keeping its SDK client and saved settings.

        Streamlit can retain an instance whose class predates the current import.
        Reusing that client's transport requires no inference or credential setup.
        """
        client = getattr(previous, "_client", None)
        return cls.from_recording(
            snapshot,
            client=client,
            build_client=client is not None,
            remove_output_limit=remove_output_limit,
            remove_input_limit=remove_input_limit,
            upgrade_bilateral_message_policy=upgrade_bilateral_message_policy,
        )

    @staticmethod
    def _recorded_transport(
        snapshot: dict[str, Any],
        metadata: dict[str, Any],
        provider: dict[str, Any],
        rules_version: str,
        *,
        remove_output_limit: bool,
        remove_input_limit: bool,
        upgrade_bilateral_message_policy: bool,
    ) -> dict[str, Any]:
        """Validate a recording's transport settings and limit/timeout transitions.

        Shared by every live adapter rebuilt from a recording. Returns the
        constructor's timeout, limit and speaking-policy arguments.
        """
        parameters = metadata.get("model_parameters")
        if not isinstance(parameters, dict):
            raise ValueError("recording model parameters are required")
        required = ("timeout_seconds", "max_output_tokens", "max_input_bytes")
        if any(key not in parameters for key in required):
            raise ValueError("recording model parameters are incomplete")
        timeout_seconds = parameters["timeout_seconds"]
        max_output_tokens = parameters["max_output_tokens"]
        max_input_bytes = parameters["max_input_bytes"]
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(float(timeout_seconds))
            or timeout_seconds <= 0
        ):
            raise ValueError("recording timeout_seconds is invalid")
        if max_output_tokens is not None and (
            isinstance(max_output_tokens, bool)
            or not isinstance(max_output_tokens, int)
            or not 1 <= max_output_tokens <= OPENAI_MAX_OUTPUT_TOKENS
        ):
            raise ValueError("recording max_output_tokens is invalid")
        if max_input_bytes is not None and (
            isinstance(max_input_bytes, bool)
            or not isinstance(max_input_bytes, int)
            or max_input_bytes <= 0
        ):
            raise ValueError("recording max_input_bytes is invalid")
        if "max_input_bytes" in provider and provider["max_input_bytes"] != max_input_bytes:
            raise ValueError("recording provider input limit differs from model parameters")
        if "max_output_tokens" in provider and provider["max_output_tokens"] != max_output_tokens:
            raise ValueError("recording provider output limit differs from model parameters")
        transition = metadata.get("output_limit_transition")
        if transition is not None:
            if (
                not isinstance(transition, dict)
                or set(transition) != {"from", "to", "starting_request_index"}
                or transition.get("from") != max_output_tokens
                or transition.get("to") is not None
                or isinstance(transition.get("starting_request_index"), bool)
                or not isinstance(transition.get("starting_request_index"), int)
            ):
                raise ValueError("recording output-limit transition is invalid")
            requests = snapshot.get("requests", [])
            if not isinstance(requests, list) or not 0 <= transition["starting_request_index"] <= len(requests):
                raise ValueError("recording output-limit transition index is invalid")
            max_output_tokens = None
        if remove_output_limit:
            max_output_tokens = None
        input_transition = metadata.get("input_limit_transition")
        if input_transition is not None:
            if (
                not isinstance(input_transition, dict)
                or set(input_transition) != {"from", "to", "starting_request_index"}
                or input_transition.get("from") != max_input_bytes
                or input_transition.get("to") is not None
                or isinstance(input_transition.get("starting_request_index"), bool)
                or not isinstance(input_transition.get("starting_request_index"), int)
            ):
                raise ValueError("recording input-limit transition is invalid")
            requests = snapshot.get("requests", [])
            if (
                not isinstance(requests, list)
                or not 0 <= input_transition["starting_request_index"] <= len(requests)
            ):
                raise ValueError("recording input-limit transition index is invalid")
            max_input_bytes = None
        if remove_input_limit:
            max_input_bytes = None
        timeout_transition = metadata.get("timeout_transition")
        if timeout_transition is not None:
            if not _valid_timeout_transition(timeout_transition, timeout_seconds):
                raise ValueError("recording timeout transition is invalid")
            requests = snapshot.get("requests", [])
            if (
                not isinstance(requests, list)
                or not 0 <= timeout_transition["starting_request_index"] <= len(requests)
            ):
                raise ValueError("recording timeout transition index is invalid")
            timeout_seconds = timeout_transition["to"]
        recorded_policy = metadata.get("bilateral_message_policy")
        recorded_policy_active = (
            isinstance(recorded_policy, dict)
            and type(recorded_policy.get("version")) is int
            and recorded_policy.get("version") == MESSAGE_POLICY_VERSION
        )
        return {
            "timeout_seconds": float(timeout_seconds),
            "max_output_tokens": max_output_tokens,
            "max_input_bytes": max_input_bytes,
            "require_speech": rules_version in {"M3", "M4"}
            and (recorded_policy_active or upgrade_bilateral_message_policy),
        }

    @classmethod
    def from_recording(
        cls,
        snapshot: dict[str, Any],
        *,
        client: Any | None = None,
        build_client: bool = True,
        remove_output_limit: bool = False,
        remove_input_limit: bool = False,
        upgrade_bilateral_message_policy: bool = False,
    ) -> "OpenAIAdapter":
        """Rebuild a live adapter from the narrowly allowed trace settings.

        Restore only known compatible economic rules and instructions, the
        recorded model ID and transport parameters. Legacy recordings retain
        their finite limits; new runs may explicitly record an uncapped input
        policy. Explicit incompatible tags fail closed.
        """
        if not isinstance(snapshot, dict):
            raise ValueError("recording snapshot must be an object")
        if snapshot.get("source_mode") != "live":
            raise ValueError("recording is not a live model run")
        model_id = snapshot.get("model_id")
        if not isinstance(model_id, str) or not model_id:
            raise ValueError("recording model_id is required")
        metadata = snapshot.get("metadata")
        if not isinstance(metadata, dict):
            raise ValueError("recording adapter metadata is required")
        provider = metadata.get("provider")
        if not isinstance(provider, dict):
            raise ValueError("recording provider metadata is required")
        rules_version = cls._recorded_rules(snapshot, metadata, provider)
        recorded_provider_model = provider.get("model_id")
        if recorded_provider_model is not None and recorded_provider_model != model_id:
            raise ValueError("recording provider model does not match model_id")
        pricing = provider.get("pricing")
        if not isinstance(pricing, dict):
            raise ValueError("recording pricing metadata is required")
        expected_pricing = {
            "model": model_id,
            "service_tier": "standard",
            "context": "short",
            "unit": "USD per 1M tokens",
            "is_estimate": True,
        }
        for key, expected in expected_pricing.items():
            if pricing.get(key) != expected:
                raise ValueError(f"recording pricing metadata has invalid {key}")

        def recorded_rate(key: str) -> float:
            value = pricing.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"recording pricing rate {key} is invalid")
            rate = float(value)
            if not math.isfinite(rate) or rate < 0:
                raise ValueError(f"recording pricing rate {key} is invalid")
            return rate

        transport = cls._recorded_transport(
            snapshot,
            metadata,
            provider,
            rules_version,
            remove_output_limit=remove_output_limit,
            remove_input_limit=remove_input_limit,
            upgrade_bilateral_message_policy=upgrade_bilateral_message_policy,
        )
        return cls(
            client=client,
            model_id=model_id,
            timeout_seconds=transport["timeout_seconds"],
            max_output_tokens=transport["max_output_tokens"],
            max_input_bytes=transport["max_input_bytes"],
            input_rate_per_million=recorded_rate("input"),
            cached_input_rate_per_million=recorded_rate("cached_input"),
            cache_write_rate_per_million=recorded_rate("cache_write"),
            output_rate_per_million=recorded_rate("output"),
            rules_version=rules_version,
            contract_version=snapshot["schema_version"] if rules_version == "M4" else None,
            build_client=build_client,
            require_speech=transport["require_speech"],
        )

    @staticmethod
    def _recorded_rules(
        snapshot: dict[str, Any], metadata: dict[str, Any], provider: dict[str, Any]
    ) -> str:
        schema_version = snapshot.get("schema_version", 1)
        if type(schema_version) is not int or schema_version not in SUPPORTED_SCHEMA_VERSIONS:
            raise ValueError("recording trace schema version is unsupported")
        rules = {1: "v1", 2: "M1", 3: "M2", 4: "M3", 5: "M4", 6: "M4", 7: "M4", 8: "M4", 9: "M4",
                 10: "M4", 11: "M4"}[schema_version]
        config = snapshot.get("config")
        if rules != "v1":
            if (
                not isinstance(config, dict)
                or type(config.get("version")) is not int
                or config.get("version") != schema_version
                or config.get("rules_version") != rules
            ):
                raise ValueError(f"recording {rules} configuration version is invalid")
            for key, expected in {
                "config_version": schema_version,
                "rules_version": rules,
                "observation_version": schema_version + 1,
                "schemas_version": schema_version,
                "action_version": schema_version,
            }.items():
                value = metadata.get(key)
                if value != expected or type(value) is not type(expected):
                    raise ValueError(f"recording {rules} metadata has invalid {key}")
        else:
            if config is not None and (
                not isinstance(config, dict) or "version" in config or "rules_version" in config
            ):
                raise ValueError(
                    "recording legacy configuration has incompatible economic versions"
                )
            for key, expected in {
                "observation_version": 2,
                "schemas_version": 1,
                "action_version": 1,
            }.items():
                if key in metadata and (
                    metadata[key] != expected or type(metadata[key]) is not int
                ):
                    raise ValueError(f"recording legacy metadata has invalid {key}")
            if metadata.get("rules_version", "v1") != "v1" or metadata.get("config_version") == 2:
                raise ValueError("recording legacy metadata has incompatible economic rules")
        expected_prompt = PROMPT_VERSIONS[M4_PROMPT_KEYS.get(schema_version, rules)]
        for source in (metadata, provider):
            if (rules != "v1" or "prompt_version" in source) and source.get(
                "prompt_version"
            ) != expected_prompt:
                raise ValueError("recording prompt version is unsupported or incompatible")
        expected_instructions = _instructions_template(rules, schema_version)
        if rules != "v1" or "instructions_template" in provider:
            actual_instructions = provider.get("instructions_template")
            if actual_instructions != expected_instructions:
                raise ValueError("recording instructions are unsupported or incompatible")
        return rules

    def _build_client(self) -> Any | None:
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            return None
        try:
            from openai import OpenAI
        except ImportError as exc:  # pragma: no cover - depends on local installation.
            raise RuntimeError(
                "OpenAI SDK is not installed; install the documented application dependencies"
            ) from exc
        return OpenAI(api_key=api_key, max_retries=0, timeout=self.timeout_seconds)

    def _request_size(
        self, observation: dict[str, Any], schema: dict[str, Any], repair_hint: str | None
    ) -> int:
        try:
            payload: dict[str, Any] = {"observation": observation}
            if repair_hint:
                payload["repair_hint"] = repair_hint
            encoded = json.dumps(
                payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            ).encode("utf-8")
            # The schema is sent as a separate Responses parameter, but
            # contributes to prompt token usage and belongs in the bound.
            schema_bytes = json.dumps(
                schema, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            ).encode("utf-8")
            instructions_bytes = _render_instructions(
                self.rules_version,
                self.contract_version,
                observation["stage"],
                require_speech=self.require_speech,
            ).format(stage=observation["stage"]).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise ValueError("observation and schema must be JSON serializable") from exc
        return len(encoded) + len(schema_bytes) + len(instructions_bytes)

    def _allowed_stages(self) -> frozenset[str]:
        if self.contract_version in REAL_WORLD_SCHEMA_VERSIONS:
            # Version 11 adds the world-market request (ADR 0042).
            return frozenset({"forecast", "select", "respond", "revise_notebook", "market"})
        if self.contract_version in NOTEBOOK_SCHEMA_VERSIONS:
            return frozenset({"forecast", "select", "respond", "revise_notebook"})
        return frozenset({"forecast", "select", "respond"})

    def validate_request(
        self,
        observation: dict[str, Any],
        schema: dict[str, Any],
        repair_hint: str | None = None,
        *,
        stage: str = _NO_STAGE,
    ) -> None:
        """Check the complete request contract before reserving spend or contacting the SDK.

        A missing transport client is a configuration failure raised here, so
        the engine records it as a preflight failure before any reservation.
        """
        self._validate_request_contract(observation, schema, repair_hint, stage=stage)
        if self._client is None:
            raise ModelFailure(
                "OpenAI API key is not configured",
                model=self.model_id,
                category="configuration",
            )

    def _validate_request_contract(
        self,
        observation: dict[str, Any],
        schema: dict[str, Any],
        repair_hint: str | None = None,
        *,
        stage: str = _NO_STAGE,
    ) -> None:
        if (
            not isinstance(observation, dict)
            or not isinstance(observation.get("stage"), str)
            or observation["stage"] not in self._allowed_stages()
        ):
            raise ModelFailure("model request stage is invalid", model=self.model_id)
        if stage is not _NO_STAGE:
            stage_name = getattr(stage, "value", stage)
            if not isinstance(stage_name, str) or stage_name not in self._allowed_stages():
                raise ModelFailure("model request stage is invalid", model=self.model_id)
            if stage_name != observation["stage"]:
                raise ModelFailure(
                    "model request stage does not match its observation", model=self.model_id
                )
        try:
            strict_schema = self._strict_schema(schema)
            request_bytes = self._request_size(observation, strict_schema, repair_hint)
        except (TypeError, ValueError) as exc:
            raise ModelFailure(
                "model request has an invalid JSON contract", model=self.model_id
            ) from exc
        if self.max_input_bytes is not None and request_bytes > self.max_input_bytes:
            raise ModelFailure(
                "model input exceeds the configured bounded request size", model=self.model_id
            )

    def reserve_cost(self, observation: dict[str, Any], schema: dict[str, Any]) -> float:
        # Estimation needs only the request contract, not a transport client.
        self._validate_request_contract(observation, schema)
        # A token cannot be wider than one UTF-8 byte. Reserve the entire
        # configured byte bound plus a small protocol margin, rather than an
        # average chars/token estimate that could under-reserve a non-ASCII
        # observation or a later repair hint. With no application byte bound,
        # reserve against the model's documented native input capacity so an
        # unknown-size repair remains conservatively accounted for.
        safety_tokens = 64
        input_bound = (self.max_input_bytes or OPENAI_MAX_INPUT_TOKENS) + safety_tokens
        long_context = input_bound > SHORT_CONTEXT_INPUT_LIMIT
        conservative_input_rate = max(
            self.input_rate_per_million, self.cache_write_rate_per_million
        )
        if long_context:
            conservative_input_rate *= LONG_CONTEXT_INPUT_MULTIPLIER
        output_rate = self.output_rate_per_million * (
            LONG_CONTEXT_OUTPUT_MULTIPLIER if long_context else 1.0
        )
        return (
            input_bound * conservative_input_rate
            + (self.max_output_tokens or OPENAI_MAX_OUTPUT_TOKENS) * output_rate
        ) / 1_000_000

    def usage_cost(self, usage: Usage) -> float:
        input_tokens = self._usage_int(usage, "input_tokens")
        output_tokens = self._usage_int(usage, "output_tokens")
        cached = self._usage_int(usage, "cached_input_tokens")
        # Usage records from before cache writes were priced have no such field.
        writes = self._usage_int(usage, "cache_write_tokens", default=0)
        if cached + writes > input_tokens:
            raise ValueError("cached and cache-write input usage cannot exceed input usage")
        return self._cost_for_tokens(input_tokens - cached - writes, cached, output_tokens, writes)

    def _cost_for_tokens(
        self, uncached_input: int, cached_input: int, output: int, cache_write_input: int = 0
    ) -> float:
        input_tokens = uncached_input + cached_input + cache_write_input
        multiplier = (
            LONG_CONTEXT_INPUT_MULTIPLIER
            if input_tokens > SHORT_CONTEXT_INPUT_LIMIT
            else 1.0
        )
        output_multiplier = (
            LONG_CONTEXT_OUTPUT_MULTIPLIER
            if input_tokens > SHORT_CONTEXT_INPUT_LIMIT
            else 1.0
        )
        return (
            uncached_input * self.input_rate_per_million * multiplier
            + cached_input * self.cached_input_rate_per_million * multiplier
            + cache_write_input * self.cache_write_rate_per_million * multiplier
            + output * self.output_rate_per_million * output_multiplier
        ) / 1_000_000

    @staticmethod
    def _usage_int(usage: Any, name: str, *, default: int | None = None) -> int:
        value = getattr(usage, name, None)
        if value is None and isinstance(usage, dict):
            value = usage.get(name)
        if value is None and default is not None:
            return default
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"provider usage field {name} is invalid")
        return value

    @staticmethod
    def _value(response: Any, name: str, default: Any = None) -> Any:
        if isinstance(response, dict):
            return response.get(name, default)
        return getattr(response, name, default)

    def _extract_usage(self, response: Any) -> Usage | None:
        raw_usage = self._value(response, "usage")
        if raw_usage is None:
            return None
        input_tokens = self._value(raw_usage, "input_tokens")
        output_tokens = self._value(raw_usage, "output_tokens")
        details = self._value(raw_usage, "input_tokens_details", {}) or {}
        cached = self._value(details, "cached_tokens", 0) or 0
        writes = self._value(details, "cache_write_tokens")
        if any(
            isinstance(v, bool) or not isinstance(v, int) or v < 0
            for v in (input_tokens, output_tokens, cached)
        ) or (
            writes is not None
            and (isinstance(writes, bool) or not isinstance(writes, int) or writes < 0)
        ):
            raise ModelFailure(
                "OpenAI returned invalid usage metadata", model=self._response_model(response)
            )
        # Cached reads and cache writes are disjoint parts of the input. Reject
        # inconsistent counts here, before pricing could raise after the paid
        # dispatch.
        if cached + (writes or 0) > input_tokens:
            raise ModelFailure(
                "OpenAI returned invalid usage metadata", model=self._response_model(response)
            )
        if writes is None:
            # The Responses SDK reports the category as a required integer. A
            # response without it cannot be reconciled exactly, so the
            # reservation stays pending as for any other unknown usage.
            return None
        return Usage(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_input_tokens=cached,
            cache_write_tokens=writes,
        )

    def _response_model(self, response: Any) -> str:
        model = self._value(response, "model")
        return model if isinstance(model, str) and model else self.model_id

    @classmethod
    def _safe_incomplete_reason(cls, response: Any) -> str | None:
        details = cls._value(response, "incomplete_details")
        reason = cls._value(details, "reason")
        return reason if isinstance(reason, str) and reason in _SAFE_INCOMPLETE_REASONS else None

    @staticmethod
    def _invalid_output_failure(
        message: str,
        usage: Usage | None,
        model: str,
        *,
        diagnostics: dict[str, Any] | None = None,
        repair_hint: str | None = None,
    ) -> ModelFailure:
        failure = ModelFailure(
            message,
            usage=usage,
            model=model,
            repair_hint=repair_hint,
            diagnostics=diagnostics,
        )
        # The engine may use this marker to permit one bounded schema-repair
        # attempt. Keep it optional so the shared contract remains lightweight.
        setattr(failure, "invalid_output", True)
        return failure

    @staticmethod
    def _response_counts(response: Any) -> tuple[int, int]:
        """Return bounded structural counts without retaining provider output."""
        items = OpenAIAdapter._value(response, "output", [])
        if not isinstance(items, list):
            return 0, 0
        item_count = len(items)
        text_part_count = 0
        for item in items:
            content = OpenAIAdapter._value(item, "content", [])
            if isinstance(content, list):
                text_part_count += sum(
                    1
                    for part in content
                    if isinstance(OpenAIAdapter._value(part, "text"), str)
                )
        return item_count, text_part_count

    @staticmethod
    def _parse_diagnostics(
        text: str,
        exc: Exception,
        *,
        output_items: int,
        text_parts: int,
    ) -> dict[str, Any]:
        """Build a small, allowlisted diagnostic record safe for persistence."""
        if isinstance(exc, json.JSONDecodeError):
            reason = "json_decode_error"
            diagnostics: dict[str, Any] = {
                "reason": reason,
                "response_chars": len(text),
                "output_items": output_items,
                "text_parts": text_parts,
                "line": exc.lineno,
                "column": exc.colno,
                "offset": exc.pos,
            }
        else:
            diagnostics = {
                "reason": "invalid_numeric_constant",
                "response_chars": len(text),
                "output_items": output_items,
                "text_parts": text_parts,
            }
        # Keep this guard close to construction so future changes cannot
        # accidentally persist provider-controlled strings or unbounded data.
        if diagnostics["reason"] not in _SAFE_PARSE_REASONS:
            raise AssertionError("unsupported parse diagnostic reason")
        return diagnostics

    @staticmethod
    def _parse_repair_hint(diagnostics: dict[str, Any]) -> str:
        hint = (
            "Return one complete JSON object matching the requested schema. "
            "Escape string contents correctly; do not use Markdown fences or add trailing text."
        )
        if diagnostics.get("reason") == "json_decode_error":
            hint += (
                " The prior response failed strict JSON parsing at "
                f"line {diagnostics['line']}, column {diagnostics['column']} "
                f"(offset {diagnostics['offset']})."
            )
        else:
            hint += " The prior response contained an invalid numeric value."
        return hint

    @staticmethod
    def _strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(schema, dict):
            raise ValueError("schema must be an object")
        result = json.loads(json.dumps(schema, allow_nan=False))
        result.pop("$schema", None)
        if result.get("type", "object") != "object":
            raise ValueError("schema root must be an object")
        properties = result.get("properties")
        if not isinstance(properties, dict):
            raise ValueError("schema must define object properties")

        def strictify(node: Any) -> Any:
            if isinstance(node, list):
                return [strictify(item) for item in node]
            if not isinstance(node, dict):
                return node
            transformed = {key: strictify(value) for key, value in node.items()}
            if transformed.get("type") == "object" or isinstance(
                transformed.get("properties"), dict
            ):
                nested_properties = transformed.get("properties", {})
                if not isinstance(nested_properties, dict):
                    raise ValueError("object schema properties must be an object")
                transformed["type"] = "object"
                transformed["required"] = list(nested_properties)
                transformed["additionalProperties"] = False
            return transformed

        result = strictify(result)
        result["type"] = "object"
        result["required"] = list(properties)
        result["additionalProperties"] = False
        return result

    @staticmethod
    def _final_answer_messages(response: Any) -> list[Any]:
        output = OpenAIAdapter._value(response, "output", [])
        if not isinstance(output, list):
            return []
        return [
            item
            for item in output
            if OpenAIAdapter._value(item, "phase") == "final_answer"
        ]

    @staticmethod
    def _phased_output_items(response: Any) -> list[Any]:
        output = OpenAIAdapter._value(response, "output", [])
        if not isinstance(output, list):
            return []
        return [item for item in output if OpenAIAdapter._value(item, "phase") is not None]

    def _response_text(self, response: Any) -> str:
        output = self._value(response, "output", [])
        final_messages = self._final_answer_messages(response)
        if len(final_messages) == 1:
            parts: list[str] = []
            for content in self._value(final_messages[0], "content", []) or []:
                if self._value(content, "type") != "output_text":
                    continue
                text = self._value(content, "text")
                if isinstance(text, str):
                    parts.append(text)
            return "".join(parts)
        output_text = self._value(response, "output_text")
        if isinstance(output_text, str) and output_text.strip():
            return output_text
        fallback_parts: list[str] = []
        for item in output or []:
            for content in self._value(item, "content", []) or []:
                text = self._value(content, "text")
                if isinstance(text, str):
                    fallback_parts.append(text)
        return "".join(fallback_parts)

    def _structured_result(
        self,
        text: str,
        usage: Usage | None,
        response_model: str,
        stage_name: str,
        observation: dict[str, Any],
        *,
        provider_label: str,
        output_items: int,
        text_parts: int,
        non_object_repair_hint: str | None = None,
    ) -> ModelResult:
        """Parse one structured response and apply the bilateral message policy.

        Shared by every live adapter once it has the response text.
        """
        def reject_constant(value: str) -> None:
            raise ValueError(f"invalid numeric constant {value}")

        try:
            data = json.loads(text, parse_constant=reject_constant)
        except (json.JSONDecodeError, ValueError) as exc:
            diagnostics = self._parse_diagnostics(
                text,
                exc,
                output_items=output_items,
                text_parts=text_parts,
            )
            raise self._invalid_output_failure(
                f"{provider_label} returned malformed JSON",
                usage,
                response_model,
                diagnostics=diagnostics,
                repair_hint=self._parse_repair_hint(diagnostics),
            ) from exc
        if not isinstance(data, dict):
            raise self._invalid_output_failure(
                f"{provider_label} returned a non-object JSON response",
                usage,
                response_model,
                repair_hint=non_object_repair_hint,
            )
        if self.bilateral_message_policy_version == MESSAGE_POLICY_VERSION and stage_name in {
            "select",
            "respond",
        }:
            try:
                validate_message_result(
                    stage=stage_name,
                    result=data,
                    observation=observation,
                )
            except ValueError as exc:
                raise self._invalid_output_failure(
                    str(exc),
                    usage,
                    response_model,
                    repair_hint=(
                        "For a trade or negotiation response, include a concise non-whitespace "
                        "message to the partner. Empty message is valid only for HOLD or investment."
                    ),
                ) from exc
        return ModelResult(data=data, usage=usage, model=response_model, raw_text=text)

    def request(
        self,
        stage: str,
        observation: dict[str, Any],
        schema: dict[str, Any],
        repair_hint: str | None = None,
    ) -> ModelResult:
        stage_name = getattr(stage, "value", stage)
        self.validate_request(observation, schema, repair_hint, stage=stage_name)
        client = self._client
        if client is None:  # validate_request rejects this; the check narrows the type.
            raise ModelFailure(
                "OpenAI API key is not configured", model=self.model_id, category="configuration"
            )
        strict_schema = self._strict_schema(schema)
        instructions = _render_instructions(
            self.rules_version,
            self.contract_version,
            stage_name,
            require_speech=self.require_speech,
        ).format(stage=stage_name)
        payload: dict[str, Any] = {"observation": observation}
        if repair_hint:
            payload["repair_hint"] = repair_hint
        try:
            request_parameters: dict[str, Any] = {
                "model": self.model_id,
                "instructions": instructions,
                "input": json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                "reasoning": {"effort": "none"},
                "service_tier": "default",
                "text": {
                    "format": {
                        "type": "json_schema",
                        "name": f"sovereign_agents_{stage_name}",
                        "strict": True,
                        "schema": strict_schema,
                    }
                },
                "store": False,
            }
            if self.max_output_tokens is not None:
                request_parameters["max_output_tokens"] = self.max_output_tokens
            # The per-request timeout keeps a retained SDK client, built with an
            # earlier client-level timeout, on this adapter's recorded setting.
            response = client.responses.create(
                **request_parameters,
                timeout=self.timeout_seconds,
            )
        except Exception as exc:
            # Provider exceptions can include request bodies or credentials. Do
            # not copy their text into traces or UI errors.
            info = classify_provider_exception(exc)
            raise ModelFailure(
                f"OpenAI request failed ({type(exc).__name__})",
                model=self.model_id,
                category=info.category,
                retryable=info.retryable,
                retry_after_seconds=info.retry_after_seconds,
                provider_diagnostics=info.diagnostics,
            ) from exc

        response_model = self.model_id
        try:
            response_model = self._response_model(response)
            response_tier = self._value(response, "service_tier") or self._value(
                response, "service_tier_used"
            )
            self.last_response_metadata = {
                "model": response_model,
                "service_tier": response_tier if isinstance(response_tier, str) else None,
            }
            usage = self._extract_usage(response)
        except ModelFailure as failure:
            raise failure
        status = self._value(response, "status")
        if status == "incomplete" or self._value(response, "incomplete_details") is not None:
            reason = self._safe_incomplete_reason(response)
            incomplete_failure = ModelFailure(
                "OpenAI returned an incomplete response"
                + (f" ({reason})" if reason is not None else ""),
                usage=usage,
                model=response_model,
                category="incomplete",
            )
            raise incomplete_failure
        if status != "completed":
            raise ModelFailure(
                "OpenAI returned a response with an invalid status",
                usage=usage,
                model=response_model,
            )
        if self._value(response, "refusal") or self._value(response, "refusal_message"):
            raise ModelFailure(
                "OpenAI refused the structured response",
                usage=usage,
                model=response_model,
                category="refusal",
            )
        for item in self._value(response, "output", []) or []:
            for content in self._value(item, "content", []) or []:
                if self._value(content, "type") == "refusal" or self._value(content, "refusal"):
                    raise ModelFailure(
                        "OpenAI refused the structured response",
                        usage=usage,
                        model=response_model,
                        category="refusal",
                    )
        final_messages = self._final_answer_messages(response)
        phased_items = self._phased_output_items(response)
        if phased_items and any(
            not isinstance(self._value(item, "phase"), str)
            or self._value(item, "phase") not in {"commentary", "final_answer"}
            or self._value(item, "type") != "message"
            or self._value(item, "role") != "assistant"
            for item in phased_items
        ):
            raise self._invalid_output_failure(
                "OpenAI returned an invalid phased final structured message",
                usage,
                response_model,
                repair_hint=(
                    "Return one assistant final answer with completed status containing exactly "
                    "one complete JSON object matching the requested schema."
                ),
            )
        if phased_items and len(final_messages) != 1:
            raise self._invalid_output_failure(
                "OpenAI returned no unique final structured message",
                usage,
                response_model,
                repair_hint=(
                    "Return one assistant final answer with completed status containing exactly "
                    "one complete JSON object matching the requested schema."
                ),
            )
        if len(final_messages) == 1:
            final_status = self._value(final_messages[0], "status")
            if isinstance(final_status, str) and final_status in {"in_progress", "incomplete"}:
                raise ModelFailure(
                    "OpenAI returned an incomplete final response",
                    usage=usage,
                    model=response_model,
                    category="incomplete",
                )
            if final_status != "completed":
                raise self._invalid_output_failure(
                    "OpenAI returned an invalid final structured message",
                    usage,
                    response_model,
                    repair_hint=(
                        "Return one assistant final answer with completed status containing exactly "
                        "one complete JSON object matching the requested schema."
                    ),
                )
        text = self._response_text(response)
        if not text:
            raise ModelFailure(
                "OpenAI returned no structured response", usage=usage, model=response_model
            )
        output_items, text_parts = self._response_counts(response)
        return self._structured_result(
            text,
            usage,
            response_model,
            stage_name,
            observation,
            provider_label="OpenAI",
            output_items=output_items,
            text_parts=text_parts,
        )


# Bound once so tests that monkeypatch ``OpenAIAdapter`` with a fake leave fakes
# untouched; only genuine adapters (and their subclasses) are lengthened.
_OPENAI_ADAPTER = OpenAIAdapter


def country_request_timeout_needs_extension(adapter: Any) -> bool:
    """Whether a live OpenAI adapter still uses a timeout below the current one."""
    return (
        isinstance(adapter, _OPENAI_ADAPTER)
        and adapter.timeout_seconds < COUNTRY_REQUEST_TIMEOUT_SECONDS
    )


def extend_country_request_timeout(adapter: Any) -> bool:
    """Lengthen a rebuilt live adapter's timeout to the current value; never shorten it.

    Callers resume through ``EpisodeController``, which records the change as a
    ``timeout_transition`` at the next request boundary (ADR 0019). Other
    adapters, including test fakes, are left unchanged.
    """
    if not country_request_timeout_needs_extension(adapter):
        return False
    adapter.timeout_seconds = COUNTRY_REQUEST_TIMEOUT_SECONDS
    adapter.metadata["timeout_seconds"] = COUNTRY_REQUEST_TIMEOUT_SECONDS
    return True
