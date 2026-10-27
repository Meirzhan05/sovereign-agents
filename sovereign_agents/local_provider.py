"""OpenAI-compatible local model adapter for the Stetson-hosted Olmo 3 server.

vLLM serves Olmo 3 7B Instruct behind an OpenAI-compatible Chat Completions
endpoint (ADR 0031, ``docs/setup/stetson-olmo-serving.md``). This adapter keeps
the OpenAI adapter's request contract, strict schema, repair hints and message
policy, and sends one stateless chat request per stage with a JSON-schema
``response_format``, which vLLM enforces with its structured-output backend.

The model runs on the owner's server, so requests cost nothing. Every dispatch
still enters a separate zero-cost ledger, so accounting stays per request while
the shared paid ledger keeps the format older checkouts read.

The server address and key always come from local environment configuration.
A recording's ``base_url`` is provenance only: rebuilding from a recording
never sends the key to an address the recording names.
"""

from __future__ import annotations

import json
import math
import os
from typing import Any

from .contracts import ModelFailure, ModelResult, Usage
from .providers import COUNTRY_REQUEST_TIMEOUT_SECONDS, OpenAIAdapter, _render_instructions
from .recovery import classify_provider_exception

LOCAL_PROVIDER = "vllm"
LOCAL_ENDPOINT = "chat.completions"
DEFAULT_LOCAL_MODEL = "allenai/Olmo-3-7B-Instruct"
DEFAULT_LOCAL_REVISION = "6e5971d9eba42665f5bd5a0fcf047f299ce1dccc"
DEFAULT_LOCAL_BASE_URL = "http://127.0.0.1:18473/v1"
# The Olmo 3 model card's recommended sampling settings.
DEFAULT_TEMPERATURE = 0.6
DEFAULT_TOP_P = 0.95
_RATE_KEYS = ("input", "cached_input", "cache_write", "output")
# vLLM does not report which revision it loaded; the recording says so.
REVISION_SOURCE = "LOCAL_MODEL_REVISION setting; not reported by the server"
_MAX_PROVENANCE_CHARS = 256
_FORMAT_REPAIR_HINT = (
    "Return one assistant message containing exactly one complete JSON object matching "
    "the requested schema."
)


def _nonempty_string(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value


def _sampling_value(value: Any, name: str, *, low: float, high: float, allow_low: bool) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number) or number > high or number < low or (not allow_low and number == low):
        raise ValueError(f"{name} is out of range")
    return number


class LocalChatAdapter(OpenAIAdapter):
    """A stateless Chat Completions adapter for an OpenAI-compatible local server.

    ``country_models`` maps a country code to the served model name of its
    fine-tuned adapter (vLLM serves LoRA adapters under their own names).
    Countries without an entry use the base model.
    """

    def __init__(
        self,
        *,
        client: Any | None = None,
        model_id: str = DEFAULT_LOCAL_MODEL,
        model_revision: str = DEFAULT_LOCAL_REVISION,
        base_url: str = DEFAULT_LOCAL_BASE_URL,
        country_models: dict[str, str] | None = None,
        temperature: float = DEFAULT_TEMPERATURE,
        top_p: float = DEFAULT_TOP_P,
        timeout_seconds: float = COUNTRY_REQUEST_TIMEOUT_SECONDS,
        max_output_tokens: int | None = None,
        max_input_bytes: int | None = None,
        require_speech: bool | None = None,
        rules_version: str = "v1",
        contract_version: int | None = None,
        build_client: bool = True,
    ) -> None:
        model_id = _nonempty_string(model_id, "model_id")
        model_revision = _nonempty_string(model_revision, "model_revision")
        base_url = _nonempty_string(base_url, "base_url")
        if country_models is not None:
            if not isinstance(country_models, dict) or not all(
                isinstance(code, str) and code and isinstance(name, str) and name.strip()
                for code, name in country_models.items()
            ):
                raise ValueError("country_models must map country codes to served model names")
        temperature = _sampling_value(temperature, "temperature", low=0.0, high=2.0, allow_low=True)
        top_p = _sampling_value(top_p, "top_p", low=0.0, high=1.0, allow_low=False)
        # The parent validates the request contract and rules versions. It is
        # built for its own model with no client; this class then replaces the
        # identity, pricing, metadata and transport.
        super().__init__(
            client=None,
            timeout_seconds=timeout_seconds,
            max_output_tokens=max_output_tokens,
            max_input_bytes=max_input_bytes,
            require_speech=require_speech,
            input_rate_per_million=0.0,
            cached_input_rate_per_million=0.0,
            cache_write_rate_per_million=0.0,
            output_rate_per_million=0.0,
            rules_version=rules_version,
            contract_version=contract_version,
            build_client=False,
        )
        self.model_id = model_id
        self.model_revision = model_revision
        self.base_url = base_url
        self.country_models = dict(country_models or {})
        self.temperature = temperature
        self.top_p = top_p
        self.pricing = {
            "model": self.model_id,
            "unit": "USD per 1M tokens",
            **{key: 0.0 for key in _RATE_KEYS},
            "is_estimate": False,
            "basis": "self-hosted model server; no per-token charge",
        }
        self.pricing_policy = {}
        self.metadata = {
            "provider": LOCAL_PROVIDER,
            "endpoint": LOCAL_ENDPOINT,
            "model_id": self.model_id,
            "model_revision": self.model_revision,
            "model_revision_source": REVISION_SOURCE,
            "base_url": self.base_url,
            "country_models": dict(self.country_models),
            "prompt_version": self.prompt_version,
            "max_output_tokens": self.max_output_tokens,
            "max_input_bytes": self.max_input_bytes,
            "timeout_seconds": self.timeout_seconds,
            "sampling": {"temperature": self.temperature, "top_p": self.top_p},
            "structured_output": "json_schema response_format",
            "pricing": dict(self.pricing),
            "instructions_template": self.instructions_template,
        }
        self._client = client if client is not None or not build_client else self._build_client()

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
        base_url: str | None = None,
    ) -> "LocalChatAdapter":
        """Rebuild a local adapter from a recording's provider settings.

        The transport address is ``base_url`` or ``LOCAL_MODEL_BASE_URL``, never
        the recorded one, which stays in the trace as provenance.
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
        if not isinstance(provider, dict) or provider.get("provider") != LOCAL_PROVIDER:
            raise ValueError("recording is not a local-model run")
        rules_version = cls._recorded_rules(snapshot, metadata, provider)
        if provider.get("model_id") != model_id:
            raise ValueError("recording provider model does not match model_id")
        if provider.get("endpoint") != LOCAL_ENDPOINT:
            raise ValueError("recording local endpoint is unsupported")
        recorded_url = provider.get("base_url")
        if not isinstance(recorded_url, str) or not recorded_url.strip():
            raise ValueError("recording base_url provenance is invalid")
        pricing = provider.get("pricing")
        if (
            not isinstance(pricing, dict)
            or pricing.get("model") != model_id
            or any(pricing.get(key) != 0.0 for key in _RATE_KEYS)
        ):
            raise ValueError("recording local pricing metadata is invalid")
        sampling = provider.get("sampling")
        if not isinstance(sampling, dict) or set(sampling) != {"temperature", "top_p"}:
            raise ValueError("recording sampling settings are invalid")
        country_models = provider.get("country_models")
        if not isinstance(country_models, dict):
            raise ValueError("recording country models are invalid")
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
            model_revision=provider.get("model_revision"),  # type: ignore[arg-type]
            base_url=base_url if base_url is not None else local_base_url_from_environment(),
            country_models=country_models or None,
            temperature=sampling["temperature"],
            top_p=sampling["top_p"],
            timeout_seconds=transport["timeout_seconds"],
            max_output_tokens=transport["max_output_tokens"],
            max_input_bytes=transport["max_input_bytes"],
            rules_version=rules_version,
            contract_version=snapshot["schema_version"] if rules_version == "M4" else None,
            build_client=build_client,
            require_speech=transport["require_speech"],
        )

    def _build_client(self) -> Any | None:
        api_key = os.environ.get("LOCAL_MODEL_API_KEY")
        if not api_key:
            return None
        try:
            from openai import OpenAI
        except ImportError as exc:  # pragma: no cover - depends on local installation.
            raise RuntimeError(
                "OpenAI SDK is not installed; install the documented application dependencies"
            ) from exc
        return OpenAI(
            api_key=api_key, base_url=self.base_url, max_retries=0, timeout=self.timeout_seconds
        )

    def validate_request(
        self,
        observation: dict[str, Any],
        schema: dict[str, Any],
        repair_hint: str | None = None,
        **kwargs: Any,
    ) -> None:
        self._validate_request_contract(observation, schema, repair_hint, **kwargs)
        if self._client is None:
            raise ModelFailure(
                "Local model API key is not configured",
                model=self.model_id,
                category="configuration",
            )

    def reserve_cost(self, observation: dict[str, Any], schema: dict[str, Any]) -> float:
        self._validate_request_contract(observation, schema)
        return 0.0

    def usage_cost(self, usage: Usage) -> float:
        input_tokens = self._usage_int(usage, "input_tokens")
        self._usage_int(usage, "output_tokens")
        if self._usage_int(usage, "cached_input_tokens") > input_tokens:
            raise ValueError("cached input usage cannot exceed input usage")
        return 0.0

    def served_model(self, observation: dict[str, Any]) -> str:
        """The served model name for the country making this request."""
        country = observation.get("country") if isinstance(observation, dict) else None
        return self.country_models.get(country, self.model_id) if isinstance(country, str) else self.model_id

    def response_provenance(self) -> dict[str, Any]:
        """What the server reported about the last dispatch, for its request record."""
        return dict(self.last_response_metadata)

    def _extract_chat_usage(self, response: Any, model: str) -> Usage | None:
        raw_usage = self._value(response, "usage")
        if raw_usage is None:
            return None
        prompt_tokens = self._value(raw_usage, "prompt_tokens")
        completion_tokens = self._value(raw_usage, "completion_tokens")
        details = self._value(raw_usage, "prompt_tokens_details") or {}
        cached = self._value(details, "cached_tokens") or 0
        if any(
            isinstance(value, bool) or not isinstance(value, int) or value < 0
            for value in (prompt_tokens, completion_tokens, cached)
        ) or cached > prompt_tokens:
            raise ModelFailure("Local model returned invalid usage metadata", model=model)
        return Usage(
            input_tokens=prompt_tokens,
            output_tokens=completion_tokens,
            cached_input_tokens=cached,
            cache_write_tokens=0,
        )

    def request(
        self,
        stage: str,
        observation: dict[str, Any],
        schema: dict[str, Any],
        repair_hint: str | None = None,
    ) -> ModelResult:
        stage_name = getattr(stage, "value", stage)
        # Cleared first so a failure before any response cannot inherit the
        # previous dispatch's server identity.
        self.last_response_metadata = {}
        self.validate_request(observation, schema, repair_hint, stage=stage_name)
        client = self._client
        if client is None:  # validate_request rejects this; the check narrows the type.
            raise ModelFailure(
                "Local model API key is not configured",
                model=self.model_id,
                category="configuration",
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
        served_model = self.served_model(observation)
        try:
            parameters: dict[str, Any] = {
                "model": served_model,
                "messages": [
                    {"role": "system", "content": instructions},
                    {
                        "role": "user",
                        "content": json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                    },
                ],
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": f"sovereign_agents_{stage_name}",
                        "schema": strict_schema,
                        "strict": True,
                    },
                },
                "temperature": self.temperature,
                "top_p": self.top_p,
            }
            if self.max_output_tokens is not None:
                parameters["max_tokens"] = self.max_output_tokens
            response = client.chat.completions.create(**parameters, timeout=self.timeout_seconds)
        except Exception as exc:
            # Provider exceptions can include request bodies or credentials. Do
            # not copy their text into traces or UI errors.
            info = classify_provider_exception(exc)
            raise ModelFailure(
                f"Local model request failed ({type(exc).__name__})",
                model=served_model,
                category=info.category,
                retryable=info.retryable,
                retry_after_seconds=info.retry_after_seconds,
                provider_diagnostics=info.diagnostics,
            ) from exc

        response_model = self._value(response, "model")
        if (
            not isinstance(response_model, str)
            or not response_model
            or len(response_model) > _MAX_PROVENANCE_CHARS
        ):
            response_model = served_model
        fingerprint = self._value(response, "system_fingerprint")
        self.last_response_metadata = {
            "model": response_model,
            "server": fingerprint
            if isinstance(fingerprint, str) and 0 < len(fingerprint) <= _MAX_PROVENANCE_CHARS
            else None,
        }
        usage = self._extract_chat_usage(response, response_model)
        choices = self._value(response, "choices")
        if not isinstance(choices, list) or len(choices) != 1:
            raise self._invalid_output_failure(
                "Local model returned no unique choice",
                usage,
                response_model,
                repair_hint=_FORMAT_REPAIR_HINT,
            )
        choice = choices[0]
        finish_reason = self._value(choice, "finish_reason")
        if finish_reason == "length":
            raise ModelFailure(
                "Local model returned an incomplete response (max_output_tokens)",
                usage=usage,
                model=response_model,
                category="incomplete",
            )
        if finish_reason != "stop":
            raise ModelFailure(
                "Local model returned a response with an invalid finish reason",
                usage=usage,
                model=response_model,
            )
        message = self._value(choice, "message")
        if self._value(message, "refusal"):
            raise ModelFailure(
                "Local model refused the structured response",
                usage=usage,
                model=response_model,
                category="refusal",
            )
        text = self._value(message, "content")
        if not isinstance(text, str) or not text.strip():
            raise ModelFailure(
                "Local model returned no structured response", usage=usage, model=response_model
            )

        return self._structured_result(
            text,
            usage,
            response_model,
            stage_name,
            observation,
            provider_label="Local model",
            output_items=1,
            text_parts=1,
            non_object_repair_hint=_FORMAT_REPAIR_HINT,
        )


def recorded_provider(snapshot: Any) -> str | None:
    """The provider named in a recording's adapter metadata, if any."""
    metadata = snapshot.get("metadata") if isinstance(snapshot, dict) else None
    provider = metadata.get("provider") if isinstance(metadata, dict) else None
    name = provider.get("provider") if isinstance(provider, dict) else None
    return name if isinstance(name, str) else None


def adapter_from_recording(
    snapshot: dict[str, Any], *, openai_adapter: Any = OpenAIAdapter, **kwargs: Any
) -> Any:
    """Rebuild the live adapter a recording was made with, OpenAI or local.

    Callers pass their own module's ``OpenAIAdapter`` as ``openai_adapter`` so
    an injected replacement (as in tests) is used for OpenAI recordings.
    """
    if recorded_provider(snapshot) == LOCAL_PROVIDER:
        return LocalChatAdapter.from_recording(snapshot, **kwargs)
    return openai_adapter.from_recording(snapshot, **kwargs)


def adapter_from_retained_session(
    snapshot: dict[str, Any], previous: Any, *, openai_adapter: Any = OpenAIAdapter, **kwargs: Any
) -> Any:
    """Refresh a retained adapter of either provider, keeping its client."""
    if recorded_provider(snapshot) == LOCAL_PROVIDER:
        return LocalChatAdapter.from_retained_session(snapshot, previous, **kwargs)
    return openai_adapter.from_retained_session(snapshot, previous, **kwargs)


def local_base_url_from_environment() -> str:
    """The model server address from ``LOCAL_MODEL_BASE_URL``, or the verified default."""
    return os.environ.get("LOCAL_MODEL_BASE_URL") or DEFAULT_LOCAL_BASE_URL


def local_adapter_from_environment(
    *, rules_version: str, contract_version: int | None = None
) -> LocalChatAdapter:
    """Build a new-run local adapter from ``LOCAL_MODEL_*`` environment settings.

    The default revision belongs to the default model only, so a different
    ``LOCAL_MODEL_ID`` must name its own ``LOCAL_MODEL_REVISION``.
    """
    model_id = os.environ.get("LOCAL_MODEL_ID") or DEFAULT_LOCAL_MODEL
    revision = os.environ.get("LOCAL_MODEL_REVISION")
    if not revision:
        if model_id != DEFAULT_LOCAL_MODEL:
            raise ValueError(
                "LOCAL_MODEL_REVISION must name the served revision of LOCAL_MODEL_ID; "
                "the default revision belongs to the default model"
            )
        revision = DEFAULT_LOCAL_REVISION
    return LocalChatAdapter(
        model_id=model_id,
        model_revision=revision,
        base_url=local_base_url_from_environment(),
        rules_version=rules_version,
        contract_version=contract_version,
    )
