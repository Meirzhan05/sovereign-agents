"""Small public contracts shared by the episode engine and model adapters."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Protocol

Stage = Literal["forecast", "select", "respond"]


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int
    cached_input_tokens: int = 0


@dataclass(frozen=True)
class ModelResult:
    data: dict[str, Any]
    usage: Usage | None = None
    model: str = "unknown"
    raw_text: str = ""


class ModelFailure(RuntimeError):
    """A safe, user-facing provider or model failure."""

    def __init__(self, message: str, usage: Usage | None = None, model: str | None = None, invalid_output: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.usage = usage
        self.model = model
        self.invalid_output = invalid_output


class ModelAdapter(Protocol):
    mode: str
    model_id: str

    def request(
        self,
        stage: Stage,
        observation: dict[str, Any],
        schema: dict[str, Any],
        repair_hint: str | None = None,
    ) -> ModelResult: ...

    def reserve_cost(self, observation: dict[str, Any], schema: dict[str, Any]) -> float: ...

    def usage_cost(self, usage: Usage) -> float: ...
