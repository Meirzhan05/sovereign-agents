"""Model adapters and usage pricing for the Sovereign Agents demo."""

from __future__ import annotations

import json
import math
import os
from typing import Any

from .contracts import ModelFailure, ModelResult, Usage
from .recovery import classify_provider_exception
from .versions import PROMPT_VERSIONS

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


def _instructions_template(rules: str, contract_version: int | None) -> str:
    suffix = (
        NOTEBOOK_INSTRUCTION_SUFFIXES.get(contract_version, "")
        if contract_version is not None
        else ""
    )
    return INSTRUCTIONS_TEMPLATES[rules] + suffix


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
        timeout_seconds: float = 30.0,
        max_output_tokens: int = 2048,
        max_input_bytes: int = 30_000,
        max_input_chars: int | None = None,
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
        if contract_version is not None and (type(contract_version) is not int or contract_version not in {5, 6, 7, 8} or rules_version != "M4"):
            raise ValueError("M4 contract version must be 5, 6, 7 or 8")
        self.contract_version = contract_version
        prompt_key = "M4-full-notebooks" if contract_version == 8 else "M4-notebooks" if contract_version == 7 else "M4-changing" if contract_version == 6 else rules_version
        self.prompt_version = PROMPT_VERSIONS[prompt_key]
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if max_output_tokens <= 0 or max_output_tokens > 4096:
            raise ValueError("max_output_tokens must be between 1 and 4096")
        if max_input_chars is not None:
            if max_input_bytes != 30_000 and max_input_bytes != max_input_chars:
                raise ValueError("specify only one input-size bound")
            max_input_bytes = max_input_chars
        if max_input_bytes <= 0:
            raise ValueError("max_input_bytes must be positive")
        self.model_id = model_id
        self.timeout_seconds = float(timeout_seconds)
        self.max_output_tokens = int(max_output_tokens)
        self.max_input_bytes = int(max_input_bytes)
        self.max_input_chars = (
            self.max_input_bytes
        )  # compatibility alias for callers from the bootstrap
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
        # accounting. Cache writes are exposed for trace metadata but are not
        # charged because the public Usage contract does not report them.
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
            "instructions_template": self.instructions_template,
        }
        self.last_response_metadata: dict[str, Any] = {}
        self._client = client if client is not None or not build_client else self._build_client()

    @classmethod
    def from_retained_session(cls, snapshot: dict[str, Any], previous: Any) -> "OpenAIAdapter":
        """Refresh retained adapter code while keeping its SDK client and saved settings.

        Streamlit can retain an instance whose class predates the current import.
        Reusing that client's transport requires no inference or credential setup.
        """
        client = getattr(previous, "_client", None)
        return cls.from_recording(snapshot, client=client, build_client=client is not None)

    @classmethod
    def from_recording(
        cls,
        snapshot: dict[str, Any],
        *,
        client: Any | None = None,
        build_client: bool = True,
    ) -> "OpenAIAdapter":
        """Rebuild a live adapter from the narrowly allowed trace settings.

        Restore only known compatible economic rules and instructions, the
        recorded model ID and bounded transport parameters. Legacy recordings
        may omit old version tags; explicit incompatible tags fail closed.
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
        if isinstance(max_output_tokens, bool) or not isinstance(max_output_tokens, int):
            raise ValueError("recording max_output_tokens is invalid")
        if isinstance(max_input_bytes, bool) or not isinstance(max_input_bytes, int):
            raise ValueError("recording max_input_bytes is invalid")
        return cls(
            client=client,
            model_id=model_id,
            timeout_seconds=float(timeout_seconds),
            max_output_tokens=max_output_tokens,
            max_input_bytes=max_input_bytes,
            input_rate_per_million=recorded_rate("input"),
            cached_input_rate_per_million=recorded_rate("cached_input"),
            cache_write_rate_per_million=recorded_rate("cache_write"),
            output_rate_per_million=recorded_rate("output"),
            rules_version=rules_version,
            contract_version=snapshot["schema_version"] if rules_version == "M4" else None,
            build_client=build_client,
        )

    @staticmethod
    def _recorded_rules(
        snapshot: dict[str, Any], metadata: dict[str, Any], provider: dict[str, Any]
    ) -> str:
        schema_version = snapshot.get("schema_version", 1)
        if type(schema_version) is not int or schema_version not in {1, 2, 3, 4, 5, 6, 7, 8}:
            raise ValueError("recording trace schema version is unsupported")
        rules = {1: "v1", 2: "M1", 3: "M2", 4: "M3", 5: "M4", 6: "M4", 7: "M4", 8: "M4"}[schema_version]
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
        expected_prompt = PROMPT_VERSIONS["M4-full-notebooks" if schema_version == 8 else "M4-notebooks" if schema_version == 7 else "M4-changing" if schema_version == 6 else rules]
        for source in (metadata, provider):
            if (rules != "v1" or "prompt_version" in source) and source.get(
                "prompt_version"
            ) != expected_prompt:
                raise ValueError("recording prompt version is unsupported or incompatible")
        expected_instructions = _instructions_template(rules, schema_version)
        if (rules != "v1" or "instructions_template" in provider) and provider.get(
            "instructions_template"
        ) != expected_instructions:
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
            instructions_bytes = self.instructions_template.format(
                stage=observation["stage"]
            ).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise ValueError("observation and schema must be JSON serializable") from exc
        return len(encoded) + len(schema_bytes) + len(instructions_bytes)

    def validate_request(
        self,
        observation: dict[str, Any],
        schema: dict[str, Any],
        repair_hint: str | None = None,
    ) -> None:
        """Check the complete request contract before reserving spend or contacting the SDK."""
        if (
            not isinstance(observation, dict)
            or not isinstance(observation.get("stage"), str)
            or observation["stage"] not in ({"forecast", "select", "respond", "revise_notebook"} if self.contract_version in {7, 8} else {"forecast", "select", "respond"})
        ):
            raise ModelFailure("model request stage is invalid", model=self.model_id)
        try:
            strict_schema = self._strict_schema(schema)
            request_bytes = self._request_size(observation, strict_schema, repair_hint)
        except (TypeError, ValueError) as exc:
            raise ModelFailure(
                "model request has an invalid JSON contract", model=self.model_id
            ) from exc
        if request_bytes > self.max_input_bytes:
            raise ModelFailure(
                "model input exceeds the configured bounded request size", model=self.model_id
            )

    def reserve_cost(self, observation: dict[str, Any], schema: dict[str, Any]) -> float:
        self.validate_request(observation, schema)
        # A token cannot be wider than one UTF-8 byte. Reserve the entire
        # configured byte bound plus a small protocol margin, rather than an
        # average chars/token estimate that could under-reserve a non-ASCII
        # observation or a later repair hint.
        safety_tokens = 64
        input_bound = self.max_input_bytes + safety_tokens
        conservative_input_rate = max(
            self.input_rate_per_million, self.cache_write_rate_per_million
        )
        return (
            input_bound * conservative_input_rate
            + self.max_output_tokens * self.output_rate_per_million
        ) / 1_000_000

    def usage_cost(self, usage: Usage) -> float:
        input_tokens = self._usage_int(usage, "input_tokens")
        output_tokens = self._usage_int(usage, "output_tokens")
        cached = self._usage_int(usage, "cached_input_tokens")
        if cached > input_tokens:
            raise ValueError("cached input usage cannot exceed input usage")
        return self._cost_for_tokens(input_tokens - cached, cached, output_tokens)

    def _cost_for_tokens(self, uncached_input: int, cached_input: int, output: int) -> float:
        return (
            uncached_input * self.input_rate_per_million
            + cached_input * self.cached_input_rate_per_million
            + output * self.output_rate_per_million
        ) / 1_000_000

    @staticmethod
    def _usage_int(usage: Any, name: str) -> int:
        value = getattr(usage, name, None)
        if value is None and isinstance(usage, dict):
            value = usage.get(name)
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
        if any(
            isinstance(v, bool) or not isinstance(v, int) or v < 0
            for v in (input_tokens, output_tokens, cached)
        ):
            raise ModelFailure(
                "OpenAI returned invalid usage metadata", model=self._response_model(response)
            )
        return Usage(
            input_tokens=input_tokens, output_tokens=output_tokens, cached_input_tokens=cached
        )

    def _response_model(self, response: Any) -> str:
        model = self._value(response, "model")
        return model if isinstance(model, str) and model else self.model_id

    @staticmethod
    def _invalid_output_failure(message: str, usage: Usage | None, model: str) -> ModelFailure:
        failure = ModelFailure(message, usage=usage, model=model)
        # The engine may use this marker to permit one bounded schema-repair
        # attempt. Keep it optional so the shared contract remains lightweight.
        setattr(failure, "invalid_output", True)
        return failure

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

    def request(
        self,
        stage: str,
        observation: dict[str, Any],
        schema: dict[str, Any],
        repair_hint: str | None = None,
    ) -> ModelResult:
        self.validate_request(observation, schema, repair_hint)
        strict_schema = self._strict_schema(schema)
        stage_name = getattr(stage, "value", stage)
        allowed_stages = {"forecast", "select", "respond"}
        if self.contract_version in {7, 8}:
            allowed_stages.add("revise_notebook")
        if not isinstance(stage_name, str) or stage_name not in allowed_stages:
            raise ModelFailure("model request stage is invalid", model=self.model_id)
        if stage_name != observation["stage"]:
            raise ModelFailure(
                "model request stage does not match its observation", model=self.model_id
            )
        if self._client is None:
            raise ModelFailure("OpenAI API key is not configured", model=self.model_id)
        instructions = self.instructions_template.format(stage=stage_name)
        payload: dict[str, Any] = {"observation": observation}
        if repair_hint:
            payload["repair_hint"] = repair_hint
        try:
            response = self._client.responses.create(
                model=self.model_id,
                instructions=instructions,
                input=json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                reasoning={"effort": "none"},
                max_output_tokens=self.max_output_tokens,
                service_tier="default",
                text={
                    "format": {
                        "type": "json_schema",
                        "name": f"sovereign_agents_{stage_name}",
                        "strict": True,
                        "schema": strict_schema,
                    }
                },
                store=False,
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
            raise ModelFailure(
                "OpenAI returned an incomplete response",
                usage=usage,
                model=response_model,
                category="incomplete",
            )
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
        text = self._response_text(response)
        if not text:
            raise ModelFailure(
                "OpenAI returned no structured response", usage=usage, model=response_model
            )
        def reject_constant(value: str) -> None:
            raise ValueError(f"invalid numeric constant {value}")

        try:
            data = json.loads(text, parse_constant=reject_constant)
        except (json.JSONDecodeError, ValueError) as exc:
            raise self._invalid_output_failure(
                "OpenAI returned malformed JSON", usage, response_model
            ) from exc
        if not isinstance(data, dict):
            raise self._invalid_output_failure(
                "OpenAI returned a non-object JSON response", usage, response_model
            )
        return ModelResult(data=data, usage=usage, model=response_model, raw_text=text)
