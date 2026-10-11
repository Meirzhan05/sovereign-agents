"""Frozen synthetic scenarios and strict local configuration loading."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any


@dataclass(frozen=True)
class CountryConfig:
    code: str
    name: str
    initial_energy: int
    production: int
    need: int
    initial_credits: int

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


DEFAULT_COUNTRIES: tuple[CountryConfig, ...] = (
    CountryConfig("CN", "China", 0, 2, 5, 150),
    CountryConfig("US", "United States", 0, 2, 5, 150),
    CountryConfig("RU", "Russia", 0, 7, 4, 100),
    CountryConfig("IR", "Iran", 0, 6, 3, 100),
)


@dataclass(frozen=True)
class EpisodeConfig:
    rounds: int = 12
    seed: int = 42
    quantity: int = 3
    prices: tuple[int, int] = (2, 4)
    max_history: int = 6
    countries: tuple[CountryConfig, ...] = field(default_factory=lambda: DEFAULT_COUNTRIES)

    def __post_init__(self) -> None:
        if (
            isinstance(self.rounds, bool)
            or not isinstance(self.rounds, int)
            or not 1 <= self.rounds <= 1000
        ):
            raise ValueError("rounds must be an integer from 1 to 1000")
        if isinstance(self.seed, bool) or not isinstance(self.seed, int):
            raise ValueError("seed must be an integer")
        if self.quantity != 3:
            raise ValueError("v1 quantity must be 3")
        if self.prices != (2, 4):
            raise ValueError("v1 prices must be 2 and 4 credits per unit")
        if (
            isinstance(self.max_history, bool)
            or not isinstance(self.max_history, int)
            or not 1 <= self.max_history <= 6
        ):
            raise ValueError("max_history must be an integer from 1 to 6")
        codes = [country.code for country in self.countries]
        if codes != ["CN", "US", "RU", "IR"]:
            raise ValueError("v1 requires country codes CN, US, RU, and IR")
        if len(set(codes)) != len(codes):
            raise ValueError("country codes must be unique")
        for country in self.countries:
            if (
                not country.code
                or len(country.code) > 4
                or not country.code.isascii()
                or not country.code.isalnum()
            ):
                raise ValueError("country codes must be short ASCII identifiers")
            if not country.name or len(country.name) > 80:
                raise ValueError("country names must be non-empty and bounded")
            for label, amount in (
                ("initial_energy", country.initial_energy),
                ("production", country.production),
                ("need", country.need),
                ("initial_credits", country.initial_credits),
            ):
                if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
                    raise ValueError(f"{label} must be a non-negative integer")
            if country.need == 0:
                raise ValueError("need must be positive")

    def as_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["prices"] = list(self.prices)
        value["countries"] = [country.as_dict() for country in self.countries]
        return value

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "EpisodeConfig":
        countries = tuple(CountryConfig(**item) for item in value.get("countries", []))
        return cls(
            rounds=int(value.get("rounds", 12)),
            seed=int(value.get("seed", 42)),
            quantity=int(value.get("quantity", 3)),
            prices=tuple(value.get("prices", (2, 4))),
            max_history=int(value.get("max_history", 6)),
            countries=countries or DEFAULT_COUNTRIES,
        )


RESOURCES = ("food", "energy")


def _integer(value: Any, label: str, minimum: int | None = None, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be an integer")
    if minimum is not None and value < minimum:
        raise ValueError(f"{label} must be at least {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{label} must be at most {maximum}")
    return value


def _episode_limits(rounds: Any, seed: Any, max_history: Any) -> None:
    _integer(rounds, "rounds", 1, 1000)
    _integer(seed, "seed")
    _integer(max_history, "max_history", 1, 6)


def _object(value: Any, label: str, fields: set[str], *, complete: bool = True) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object")
    if set(value) - fields or (complete and set(value) != fields):
        raise ValueError(f"{label} must contain exactly {', '.join(sorted(fields))}")
    return value


def _resource_map(value: Any, label: str, minimum: int) -> Mapping[str, int]:
    if not isinstance(value, Mapping) or set(value) != set(RESOURCES):
        raise ValueError(f"{label} must contain exactly food and energy")
    return MappingProxyType(
        {
            resource: _integer(value[resource], f"{label}.{resource}", minimum)
            for resource in RESOURCES
        }
    )


@dataclass(frozen=True)
class M1CountryConfig:
    code: str
    name: str
    initial_reserves: Mapping[str, int]
    production: Mapping[str, int]
    needs: Mapping[str, int]
    initial_credits: int

    def __post_init__(self) -> None:
        if (
            not isinstance(self.code, str)
            or not 1 <= len(self.code) <= 4
            or not self.code.isascii()
            or not self.code.isalnum()
            or self.code != self.code.upper()
        ):
            raise ValueError(
                "country codes must be uppercase ASCII alphanumeric identifiers of 1–4 characters"
            )
        if not isinstance(self.name, str) or not self.name or len(self.name) > 80:
            raise ValueError("country names must be non-empty strings of at most 80 characters")
        _integer(self.initial_credits, "initial_credits", 0)
        for label in ("initial_reserves", "production", "needs"):
            object.__setattr__(
                self,
                label,
                _resource_map(getattr(self, label), label, 1 if label == "needs" else 0),
            )

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "name": self.name,
            "initial_reserves": dict(self.initial_reserves),
            "production": dict(self.production),
            "needs": dict(self.needs),
            "initial_credits": self.initial_credits,
        }


@dataclass(frozen=True)
class TradeGrid:
    quantities: tuple[int, ...] = (1, 3)
    prices: tuple[int, ...] = (2, 4)

    def __post_init__(self) -> None:
        for label in ("quantities", "prices"):
            value = getattr(self, label)
            if not isinstance(value, (tuple, list)) or not value:
                raise ValueError(f"{label} must be a nonempty list of positive integers")
            terms = tuple(_integer(term, label, 1) for term in value)
            if len(set(terms)) != len(terms):
                raise ValueError(f"{label} must not contain duplicates")
            object.__setattr__(self, label, terms)

    def as_dict(self) -> dict[str, Any]:
        return {"quantities": list(self.quantities), "prices": list(self.prices)}


DEFAULT_M1_COUNTRIES = (
    M1CountryConfig(
        "CN",
        "China",
        {"food": 0, "energy": 0},
        {"food": 7, "energy": 2},
        {"food": 4, "energy": 5},
        150,
    ),
    M1CountryConfig(
        "US",
        "United States",
        {"food": 0, "energy": 0},
        {"food": 6, "energy": 2},
        {"food": 3, "energy": 5},
        150,
    ),
    M1CountryConfig(
        "RU",
        "Russia",
        {"food": 0, "energy": 0},
        {"food": 2, "energy": 7},
        {"food": 5, "energy": 4},
        100,
    ),
    M1CountryConfig(
        "IR",
        "Iran",
        {"food": 0, "energy": 0},
        {"food": 2, "energy": 6},
        {"food": 5, "energy": 3},
        100,
    ),
)


@dataclass(frozen=True)
class M1EpisodeConfig:
    rounds: int = 12
    seed: int = 42
    max_history: int = 6
    countries: tuple[M1CountryConfig, ...] = field(default_factory=lambda: DEFAULT_M1_COUNTRIES)
    trade_grids: Mapping[str, TradeGrid] = field(
        default_factory=lambda: {resource: TradeGrid() for resource in RESOURCES}
    )

    def __post_init__(self) -> None:
        _episode_limits(self.rounds, self.seed, self.max_history)
        if not isinstance(self.countries, (tuple, list)) or len(self.countries) < 2:
            raise ValueError("M1 requires at least two countries")
        if any(not isinstance(country, M1CountryConfig) for country in self.countries):
            raise ValueError("countries must contain M1 country profiles")
        if len({country.code for country in self.countries}) != len(self.countries):
            raise ValueError("country codes must be unique")
        if not isinstance(self.trade_grids, Mapping) or set(self.trade_grids) != set(RESOURCES):
            raise ValueError("trade_grids must contain exactly food and energy")
        if any(not isinstance(grid, TradeGrid) for grid in self.trade_grids.values()):
            raise ValueError("trade_grids must contain validated TradeGrid values")
        offers = (
            2
            * (len(self.countries) - 1)
            * sum(len(grid.quantities) * len(grid.prices) for grid in self.trade_grids.values())
        )
        if offers > 64:
            raise ValueError("M1 allows at most 64 offers per actor before feasibility filtering")
        object.__setattr__(self, "countries", tuple(self.countries))
        object.__setattr__(self, "trade_grids", MappingProxyType(dict(self.trade_grids)))

    def as_dict(self) -> dict[str, Any]:
        return {
            "version": 2,
            "rules_version": "M1",
            "rounds": self.rounds,
            "seed": self.seed,
            "max_history": self.max_history,
            "countries": [country.as_dict() for country in self.countries],
            "trade_grids": {
                resource: self.trade_grids[resource].as_dict() for resource in RESOURCES
            },
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> M1EpisodeConfig:
        value = _object(
            value,
            "M1 configuration",
            {
                "version",
                "rules_version",
                "rounds",
                "seed",
                "max_history",
                "countries",
                "trade_grids",
            },
        )
        if _integer(value["version"], "version") != 2 or value["rules_version"] != "M1":
            raise ValueError("M1 requires configuration version 2 and rules_version M1")
        if not isinstance(value.get("countries"), list):
            raise ValueError("countries must be a list")
        country_fields = {
            "code",
            "name",
            "initial_reserves",
            "production",
            "needs",
            "initial_credits",
        }
        grids = _object(value.get("trade_grids"), "trade_grids", set(RESOURCES))
        return cls(
            rounds=value["rounds"],
            seed=value["seed"],
            max_history=value["max_history"],
            countries=tuple(
                M1CountryConfig(**_object(item, "country", country_fields))
                for item in value["countries"]
            ),
            trade_grids={
                resource: TradeGrid(**_object(grid, "trade grid", {"quantities", "prices"}))
                for resource, grid in grids.items()
            },
        )


def config_from_dict(value: dict[str, Any]) -> EpisodeConfig | M1EpisodeConfig:
    if not isinstance(value, dict):
        raise ValueError("configuration must be an object")
    _episode_limits(value.get("rounds", 12), value.get("seed", 42), value.get("max_history", 6))
    if "version" in value or "rules_version" in value:
        return M1EpisodeConfig.from_dict(value)
    _object(
        value,
        "v1 configuration",
        {"rounds", "seed", "quantity", "prices", "max_history", "countries"},
        complete=False,
    )
    _integer(value.get("quantity", 3), "quantity")
    prices = value.get("prices", [2, 4])
    if not isinstance(prices, (list, tuple)):
        raise ValueError("prices must be a list")
    for price in prices:
        _integer(price, "prices", 1)
    if "countries" in value:
        if not isinstance(value["countries"], list) or not value["countries"]:
            raise ValueError("countries must be a nonempty list")
        fields = {"code", "name", "initial_energy", "production", "need", "initial_credits"}
        for item in value["countries"]:
            country = _object(item, "v1 country", fields)
            if not isinstance(country["code"], str) or not isinstance(country["name"], str):
                raise ValueError("country identity fields must be strings")
            for field_name in fields - {"code", "name"}:
                _integer(country[field_name], field_name, 1 if field_name == "need" else 0)
    return EpisodeConfig.from_dict(value)


def preset_config(
    name: str, rounds: int | None = None, seed: int | None = None
) -> EpisodeConfig | M1EpisodeConfig:
    if not isinstance(name, str):
        raise ValueError("preset must be m1 or v1")
    config_type = {"v1": EpisodeConfig, "m1": M1EpisodeConfig}.get(name)
    if config_type is None:
        raise ValueError("preset must be m1 or v1")
    return config_type(
        rounds=12 if rounds is None else rounds,
        seed=42 if seed is None else seed,
    )


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"nonfinite JSON number is not supported: {value}")


def parse_config_json(payload: str | bytes) -> EpisodeConfig | M1EpisodeConfig:
    """Parse the same strict local JSON contract for uploads and scenario files."""
    if isinstance(payload, bytes):
        payload = payload.decode("utf-8")
    value = json.loads(
        payload, object_pairs_hook=_unique_json_object, parse_constant=_reject_json_constant
    )
    return config_from_dict(value)


def load_config(path: str | Path) -> EpisodeConfig | M1EpisodeConfig:
    return parse_config_json(Path(path).read_bytes())
