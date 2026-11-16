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
from dataclasses import replace
from typing import Any

from .contracts import ModelFailure, ModelResult, Usage
from .message_policy import MESSAGE_POLICY_VERSION, requires_trade_message
from .providers import COUNTRY_REQUEST_TIMEOUT_SECONDS, OpenAIAdapter, _render_instructions
from .recovery import classify_provider_exception

LOCAL_PROVIDER = "vllm"
LOCAL_ENDPOINT = "chat.completions"
DEFAULT_LOCAL_MODEL = "allenai/Olmo-3-7B-Instruct"
DEFAULT_LOCAL_REVISION = "6e5971d9eba42665f5bd5a0fcf047f299ce1dccc"
DEFAULT_LOCAL_BASE_URL = "http://127.0.0.1:18473/v1"
# The four countries every configuration version uses; a per-country served
# model can be named only for these codes.
LOCAL_COUNTRY_CODES = ("CN", "US", "RU", "IR")
# The Olmo 3 model card's recommended sampling settings.
DEFAULT_TEMPERATURE = 0.6
DEFAULT_TOP_P = 0.95
_RATE_KEYS = ("input", "cached_input", "cache_write", "output")
# vLLM does not report which revision it loaded; the recording says so.
REVISION_SOURCE = "LOCAL_MODEL_REVISION setting; not reported by the server"
_MAX_PROVENANCE_CHARS = 256
# A 7B model under schema-constrained decoding can loop inside an unbounded
# string until the context runs out (the first Olmo smoke test spent 12,591
# tokens in one select stage). vLLM enforces maxLength during generation, so
# free-text fields get a cap in the schema sent to the server. ``message``
# matches the 280-character bilateral message policy.
LOCAL_STRING_LIMITS = {"message": 280}
LOCAL_DEFAULT_STRING_LIMIT = 400
# The base of max_tokens when the run has no output limit, so a runaway
# response fails in seconds instead of filling the context window; see
# ``_output_budget``.
LOCAL_MAX_TOKENS_BACKSTOP = 2048
LOCAL_TOKENS_PER_LEAF = 24
# The served context length (``--max-model-len`` in docs/setup/start-olmo.sh).
DEFAULT_LOCAL_MAX_MODEL_LEN = 16384
LOCAL_CONTEXT_MARGIN_TOKENS = 256
# Olmo 3 prompts in the first 12-round run averaged 3.1 to 4.2 characters per
# token (chat template included); 3 keeps the estimate above the real count.
LOCAL_PROMPT_CHARS_PER_TOKEN = 3
LOCAL_MIN_OUTPUT_TOKENS = 512
# Names the rules in ``_local_schema``; recorded with every dispatch so a
# trace says which constraints the server enforced. Change it with the rules.
LOCAL_SCHEMA_VERSION = "local-schema-3"
LOCAL_SCHEMA_RULES = (
    "free-text strings capped by maxLength",
    "counter_id only with COUNTER, decision generated first",
    "message empty for HOLD and investment, non-empty for trades and responses",
    "notebook evidence_refs only from observable_evidence_ids",
)
# The server flags start-olmo.sh passes; without them Olmo 3 can emit endless
# whitespace between JSON fields. Recorded as expected settings, since the
# server does not report them.
EXPECTED_SERVER_SETTINGS = {
    "structured_outputs_backend": "xgrammar",
    "disable_any_whitespace": True,
    "max_model_len": DEFAULT_LOCAL_MAX_MODEL_LEN,
}
_FORMAT_REPAIR_HINT = (
    "Return one assistant message containing exactly one complete JSON object matching "
    "the requested schema."
)
_TRUNCATION_REPAIR_HINT = (
    "The previous response was cut off before the JSON object ended. Keep every text "
    "field short and return one complete JSON object matching the requested schema."
)
# Keys that describe the same property as the schema holding them.
_SAME_PROPERTY_KEYS = frozenset({"items", "anyOf", "oneOf", "allOf"})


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


def _bound_free_text(schema: Any, name: str | None = None) -> Any:
    """Return a copy of ``schema`` with a maxLength on every unbounded free-text string."""
    if isinstance(schema, list):
        # anyOf/oneOf/allOf branches describe the same property as their parent.
        return [_bound_free_text(item, name) for item in schema]
    if not isinstance(schema, dict):
        return schema
    bounded = {
        key: (
            {prop: _bound_free_text(sub, prop) for prop, sub in value.items()}
            if key == "properties" and isinstance(value, dict)
            else _bound_free_text(value, name if key in _SAME_PROPERTY_KEYS else None)
        )
        for key, value in schema.items()
    }
    kind = bounded.get("type")
    is_string = kind == "string" or (isinstance(kind, list) and "string" in kind)
    constrained = any(key in bounded for key in ("enum", "const", "pattern", "format", "maxLength"))
    if is_string and not constrained:
        bounded["maxLength"] = LOCAL_STRING_LIMITS.get(name or "", LOCAL_DEFAULT_STRING_LIMIT)
    return bounded


def _split_shapes(
    schema: dict[str, Any], lead: tuple[str, ...], variants: list[dict[str, Any]]
) -> dict[str, Any]:
    """One schema shape per variant of property overrides, as an anyOf when several.

    Constrained decoding writes properties in schema order, so the properties in
    ``lead`` come first: the field that picks a shape is generated before the
    fields that depend on it.
    """
    properties = schema["properties"]
    required = schema.get("required")
    shapes = []
    for overrides in variants:
        merged = {**properties, **overrides}
        ordered = {key: merged[key] for key in lead if key in merged}
        ordered.update({key: value for key, value in merged.items() if key not in ordered})
        shape = {**schema, "properties": ordered}
        if isinstance(required, list):
            shape["required"] = [key for key in ordered if key in required]
        shapes.append(shape)
    if not shapes:
        return schema
    return shapes[0] if len(shapes) == 1 else {"anyOf": shapes}


def _tie_counter_id_to_decision(schema: dict[str, Any]) -> dict[str, Any]:
    """Encode "counter_id only with COUNTER" in the schema the server enforces.

    The engine's response schema lists ``decision`` and ``counter_id``
    independently and rejects a counter_id with ACCEPT or REJECT afterwards.
    Olmo 3 7B repeated that mistake through its one repair, so the local schema
    offers two shapes instead: ACCEPT or REJECT with a null counter_id, or
    COUNTER with one of the offered counter IDs. ``decision`` is generated
    first, so the model chooses it rather than having it implied by a counter
    ID already written. Other schemas pass unchanged.
    """
    properties = schema.get("properties")
    if not isinstance(properties, dict):
        return schema
    decision = properties.get("decision")
    counter = properties.get("counter_id")
    if not (isinstance(decision, dict) and isinstance(counter, dict)):
        return schema
    if not (
        isinstance(decision.get("enum"), list)
        and "COUNTER" in decision["enum"]
        and isinstance(counter.get("enum"), list)
    ):
        return _split_shapes(schema, ("decision", "counter_id"), [{}])
    plain = [value for value in decision["enum"] if value != "COUNTER"]
    counter_ids = [value for value in counter["enum"] if isinstance(value, str)]
    variants = []
    if plain:
        variants.append(
            {"decision": {"type": "string", "enum": plain}, "counter_id": {"type": "null"}}
        )
    if counter_ids:
        variants.append(
            {
                "decision": {"type": "string", "enum": ["COUNTER"]},
                "counter_id": {"type": "string", "enum": counter_ids},
            }
        )
    return _split_shapes(schema, ("decision", "counter_id"), variants)


def _tie_message_to_action(
    schema: dict[str, Any], stage: str, observation: dict[str, Any]
) -> dict[str, Any]:
    """Encode the bilateral message policy (``message_policy.py``) in the schema.

    At select, HOLD and investment choices carry an empty message and trades a
    non-empty one; at respond, every response carries a non-empty message. The
    engine still validates the result; this only stops the server producing a
    form the policy rejects (Olmo 3 7B wrote a message with HOLD and repeated it
    through its repair). xgrammar rejects ``pattern`` here, so a whitespace-only
    message still reaches the engine's check and its repair.
    """
    properties = schema.get("properties")
    if not isinstance(properties, dict) or not isinstance(properties.get("message"), dict):
        return schema
    spoken = {**properties["message"], "type": "string", "minLength": 1}
    if stage == "respond":
        return {**schema, "properties": {**properties, "message": spoken}}
    # Versions 1-10 name the choice ``action_id``; version 11 (ADR 0041) names it
    # ``action`` (OFFER or HOLD). The first live version 11 run on Olmo stopped at a
    # HOLD with a message because only ``action_id`` was tied to the message.
    key = "action_id" if "action_id" in properties else "action"
    action = properties.get(key)
    if stage != "select" or not isinstance(action, dict) or not isinstance(action.get("enum"), list):
        return schema

    def speaks(action_id: Any) -> bool:
        try:
            return requires_trade_message(
                stage=stage, result={key: action_id}, observation=observation
            )
        except ValueError:
            return True

    silent_ids = [value for value in action["enum"] if not speaks(value)]
    trade_ids = [value for value in action["enum"] if speaks(value)]
    # Version 11 also requires HOLD to leave the offer terms null and OFFER to fill
    # them; Olmo filled them with HOLD and repeated it through its repair.
    hold_terms: dict[str, Any] = {}
    offer_terms: dict[str, Any] = {}
    if key == "action":
        for factor in ("partner", "direction", "size", "price_point"):
            spec = properties.get(factor)
            if not isinstance(spec, dict) or not isinstance(spec.get("enum"), list):
                continue
            hold_terms[factor] = {"type": "null"}
            offer_terms[factor] = {
                "type": "string",
                "enum": [value for value in spec["enum"] if value is not None],
            }
    variants = []
    if silent_ids:
        variants.append(
            {
                key: {"type": "string", "enum": silent_ids},
                **hold_terms,
                "message": {"type": "string", "maxLength": 0},
            }
        )
    if trade_ids:
        variants.append(
            {key: {"type": "string", "enum": trade_ids}, **offer_terms, "message": spoken}
        )
    return _split_shapes(schema, (key,), variants)


def _limit_evidence_refs(schema: dict[str, Any], observation: dict[str, Any]) -> dict[str, Any]:
    """Allow only the observation's evidence IDs in a notebook's evidence_refs.

    ``notebooks.py`` rejects any reference not in ``observable_evidence_ids``;
    Olmo 3 7B invented IDs such as "own-facts:IR:round-end:10" and repeated one
    through its repair, which stopped a 12-round run in round 10. With no
    observable evidence the list must be empty.
    """
    properties = schema.get("properties")
    if not isinstance(properties, dict):
        return schema
    refs = properties.get("evidence_refs")
    allowed = observation.get("observable_evidence_ids") if isinstance(observation, dict) else None
    if (
        not isinstance(refs, dict)
        or not isinstance(allowed, list)
        or not all(isinstance(value, str) for value in allowed)
    ):
        return schema
    ids = list(dict.fromkeys(allowed))
    if not ids:
        limited = {**refs, "maxItems": 0}
    elif len(ids) <= _MAX_EVIDENCE_REFS:
        # One yes/no field per allowed reference, so no reference can repeat: xgrammar
        # rejects ``uniqueItems``, and Olmo 3 7B repeated references through two
        # repairs (live version 11 run, November 16, 2026). ``_refs_from_flags``
        # turns the answer back into the engine's list.
        limited = {
            "type": "object",
            "properties": {ref: {"type": "boolean"} for ref in ids},
            "required": ids,
            "additionalProperties": False,
        }
    else:
        limited = {**refs, "items": {"type": "string", "enum": ids}}
    return {**schema, "properties": {**properties, "evidence_refs": limited}}


_MAX_EVIDENCE_REFS = 12  # notebooks.validate_notebook's limit


def _refs_from_flags(result: ModelResult, stage: str, observation: dict[str, Any]) -> ModelResult:
    """The engine's ``evidence_refs`` list from the yes/no form of ``_limit_evidence_refs``.

    The references marked true, in the observation's order; the raw text keeps the
    model's own answer. Any other shape is returned unchanged for the engine to judge.
    """
    data = result.data
    flags = data.get("evidence_refs") if isinstance(data, dict) else None
    allowed = observation.get("observable_evidence_ids")
    if stage != "revise_notebook" or not isinstance(flags, dict) or not isinstance(allowed, list):
        return result
    refs = [ref for ref in dict.fromkeys(allowed) if flags.get(ref) is True]
    return replace(result, data={**data, "evidence_refs": refs})


def _local_schema(
    strict_schema: dict[str, Any],
    *,
    stage: str = "",
    observation: dict[str, Any] | None = None,
    message_policy: bool = False,
) -> dict[str, Any]:
    """The schema sent to vLLM: length caps, the message policy and the counter_id rule."""
    schema = _bound_free_text(strict_schema)
    if stage == "revise_notebook":
        schema = _limit_evidence_refs(schema, observation or {})
    if message_policy:
        schema = _tie_message_to_action(schema, stage, observation or {})
    return _tie_counter_id_to_decision(schema)


def _schema_leaves(schema: Any) -> int:
    """Count the leaf values a schema can ask for, to size the output budget."""
    if isinstance(schema, list):
        return max((_schema_leaves(item) for item in schema), default=0)
    if not isinstance(schema, dict):
        return 0
    for key in ("anyOf", "oneOf"):
        if isinstance(schema.get(key), list):
            return _schema_leaves(schema[key])
    properties = schema.get("properties")
    if isinstance(properties, dict):
        return sum(max(1, _schema_leaves(sub)) for sub in properties.values())
    items = schema.get("items")
    if isinstance(items, dict):
        count = schema.get("maxItems")
        repeats = count if isinstance(count, int) and not isinstance(count, bool) else 8
        return repeats * max(1, _schema_leaves(items))
    return 1


def _output_budget(schema: dict[str, Any], prompt_chars: int, max_model_len: int) -> int:
    """max_tokens for a request with no run output limit.

    The backstop grows with the number of leaf values the schema asks for (a
    forecast over many candidates needs more than one decision) and never asks
    for more than the context window leaves after a conservative prompt estimate.
    """
    wanted = LOCAL_MAX_TOKENS_BACKSTOP + LOCAL_TOKENS_PER_LEAF * _schema_leaves(schema)
    prompt_tokens = math.ceil(prompt_chars / LOCAL_PROMPT_CHARS_PER_TOKEN)
    room = max_model_len - prompt_tokens - LOCAL_CONTEXT_MARGIN_TOKENS
    return min(wanted, max(room, LOCAL_MIN_OUTPUT_TOKENS))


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
        max_model_len: int = DEFAULT_LOCAL_MAX_MODEL_LEN,
    ) -> None:
        model_id = _nonempty_string(model_id, "model_id")
        if isinstance(max_model_len, bool) or not isinstance(max_model_len, int) or max_model_len < 1024:
            raise ValueError("max_model_len must be an integer of at least 1024")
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
        self.max_model_len = max_model_len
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
            "string_length_caps": {
                **LOCAL_STRING_LIMITS,
                "other_free_text": LOCAL_DEFAULT_STRING_LIMIT,
            },
            "max_tokens_backstop": {
                "base": LOCAL_MAX_TOKENS_BACKSTOP,
                "per_schema_leaf": LOCAL_TOKENS_PER_LEAF,
                "context_margin": LOCAL_CONTEXT_MARGIN_TOKENS,
                "prompt_chars_per_token": LOCAL_PROMPT_CHARS_PER_TOKEN,
                "minimum": LOCAL_MIN_OUTPUT_TOKENS,
            },
            "schema_version": LOCAL_SCHEMA_VERSION,
            "schema_rules": list(LOCAL_SCHEMA_RULES),
            "expected_server_settings": {**EXPECTED_SERVER_SETTINGS, "max_model_len": self.max_model_len},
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
            max_model_len=local_max_model_len_from_environment(),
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
        strict_schema = _local_schema(
            self._strict_schema(schema),
            stage=stage_name,
            observation=observation,
            message_policy=self.bilateral_message_policy_version == MESSAGE_POLICY_VERSION,
        )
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
        user_content = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        backstop = self.max_output_tokens is None
        max_tokens = (
            _output_budget(strict_schema, len(instructions) + len(user_content), self.max_model_len)
            if backstop
            else self.max_output_tokens
        )
        try:
            parameters: dict[str, Any] = {
                "model": served_model,
                "messages": [
                    {"role": "system", "content": instructions},
                    {"role": "user", "content": user_content},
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
                "max_tokens": max_tokens,
            }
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
            "local_schema": LOCAL_SCHEMA_VERSION,
            "max_tokens": max_tokens,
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
        if finish_reason == "length" and backstop:
            # The run set no output limit; the adapter's own backstop cut a
            # runaway response, which a repair can correct.
            raise self._invalid_output_failure(
                f"Local model response exceeded the output backstop ({max_tokens} tokens)",
                usage,
                response_model,
                repair_hint=_TRUNCATION_REPAIR_HINT,
            )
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

        result = self._structured_result(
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
        return _refs_from_flags(result, stage_name, observation)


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


def local_max_model_len_from_environment() -> int:
    """The served context length from ``LOCAL_MODEL_MAX_MODEL_LEN``, or the verified default."""
    value = os.environ.get("LOCAL_MODEL_MAX_MODEL_LEN")
    if not value:
        return DEFAULT_LOCAL_MAX_MODEL_LEN
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError("LOCAL_MODEL_MAX_MODEL_LEN must be an integer") from exc


def local_country_models_from_environment() -> dict[str, str]:
    """Per-country served model names from ``LOCAL_MODEL_COUNTRY_MODELS``.

    The value lists ``CODE=served-name`` pairs separated by commas, for example
    ``CN=m7-run1-china,US=m7-run1-united_states``. The names are the
    ``--lora-modules`` names the server was started with
    (``docs/setup/start-olmo-adapters.sh``). Unset or empty means every country
    uses the base model.
    """
    raw = os.environ.get("LOCAL_MODEL_COUNTRY_MODELS", "").strip()
    if not raw:
        return {}
    country_models: dict[str, str] = {}
    for entry in raw.split(","):
        code, separator, name = (part.strip() for part in entry.partition("="))
        if not separator or not code or not name:
            raise ValueError("LOCAL_MODEL_COUNTRY_MODELS entries must be CODE=served-name")
        if code not in LOCAL_COUNTRY_CODES:
            raise ValueError(
                f"LOCAL_MODEL_COUNTRY_MODELS names unknown country {code!r}; "
                f"expected one of {', '.join(LOCAL_COUNTRY_CODES)}"
            )
        if code in country_models:
            raise ValueError(f"LOCAL_MODEL_COUNTRY_MODELS names {code} twice")
        country_models[code] = name
    return country_models


def local_adapter_from_environment(
    *, rules_version: str, contract_version: int | None = None
) -> LocalChatAdapter:
    """Build a new-run local adapter from ``LOCAL_MODEL_*`` environment settings.

    The default revision belongs to the default model only, so a different
    ``LOCAL_MODEL_ID`` must name its own ``LOCAL_MODEL_REVISION``. Countries
    named in ``LOCAL_MODEL_COUNTRY_MODELS`` use their own served adapter.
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
        country_models=local_country_models_from_environment() or None,
        rules_version=rules_version,
        contract_version=contract_version,
        max_model_len=local_max_model_len_from_environment(),
    )
