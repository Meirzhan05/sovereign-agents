"""Frozen synthetic scenarios and strict local configuration loading."""

from __future__ import annotations

import json
import random
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import asdict, dataclass, field, fields
from functools import cached_property
from pathlib import Path
from types import MappingProxyType
from typing import Any, ClassVar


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

# New-run (current M4) economic quantities stay far below float overflow, so a
# configuration that passes validation can always be priced before inference.
MAX_CONFIG_MAGNITUDE = 10**9
# Event sampling defaults exist only for the 12-round episode they were designed for.
DEFAULT_EVENT_ROUNDS = 12
DEFAULT_EVENT_ROUND_BOUNDS = (5, 9)
DEFAULT_EVENT_COUNT_RANGE = (1, 3)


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


def _resource_map(
    value: Any, label: str, minimum: int, resources: tuple[str, ...] = RESOURCES
) -> Mapping[str, int]:
    if not isinstance(value, Mapping) or set(value) != set(resources):
        raise ValueError(f"{label} must contain exactly {' and '.join(resources)}")
    return MappingProxyType(
        {
            resource: _integer(value[resource], f"{label}.{resource}", minimum)
            for resource in resources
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

    # Resources a profile holds; configuration version 11 overrides it with the
    # five real series. Every earlier version keeps food and energy.
    RESOURCE_NAMES: ClassVar[tuple[str, ...]] = RESOURCES
    # The smallest need a profile may hold; version 11 allows zero (a real-data
    # importer may need none of a series, ADR 0043).
    MIN_NEED: ClassVar[int] = 1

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
                _resource_map(
                    getattr(self, label),
                    label,
                    type(self).MIN_NEED if label == "needs" else 0,
                    type(self).RESOURCE_NAMES,
                ),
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

    # Traded resources and the per-actor offer bound before feasibility
    # filtering. Version 11 overrides both (ADR 0041); earlier versions keep
    # food/energy and 64.
    RESOURCE_NAMES: ClassVar[tuple[str, ...]] = RESOURCES
    MAX_OFFERS: ClassVar[int] = 64

    def __post_init__(self) -> None:
        _episode_limits(self.rounds, self.seed, self.max_history)
        if not isinstance(self.countries, (tuple, list)) or len(self.countries) < 2:
            raise ValueError("M1 requires at least two countries")
        if any(not isinstance(country, M1CountryConfig) for country in self.countries):
            raise ValueError("countries must contain M1 country profiles")
        if len({country.code for country in self.countries}) != len(self.countries):
            raise ValueError("country codes must be unique")
        resources = type(self).RESOURCE_NAMES
        if not isinstance(self.trade_grids, Mapping) or set(self.trade_grids) != set(resources):
            raise ValueError(f"trade_grids must contain exactly {' and '.join(resources)}")
        if any(not isinstance(grid, TradeGrid) for grid in self.trade_grids.values()):
            raise ValueError("trade_grids must contain validated TradeGrid values")
        offers = (
            2
            * (len(self.countries) - 1)
            * sum(len(grid.quantities) * len(grid.prices) for grid in self.trade_grids.values())
        )
        if offers > type(self).MAX_OFFERS:
            raise ValueError(
                f"M1 allows at most {type(self).MAX_OFFERS} offers per actor before feasibility filtering"
            )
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
                resource: self.trade_grids[resource].as_dict()
                for resource in type(self).RESOURCE_NAMES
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


@dataclass(frozen=True)
class InvestmentRules:
    cost: int = 12
    delay: int = 2
    capacity_gain: int = 1

    def __post_init__(self) -> None:
        for name in ("cost", "delay", "capacity_gain"):
            _integer(getattr(self, name), f"investment_rules.{name}", 1, 1000)

    def as_dict(self) -> dict[str, int]:
        return {"cost": self.cost, "delay": self.delay, "capacity_gain": self.capacity_gain}


@dataclass(frozen=True)
class M2EpisodeConfig(M1EpisodeConfig):
    investment_rules: InvestmentRules = field(default_factory=InvestmentRules)

    def __post_init__(self) -> None:
        super().__post_init__()
        if not isinstance(self.investment_rules, InvestmentRules):
            raise ValueError("investment_rules must contain validated InvestmentRules")

    def as_dict(self) -> dict[str, Any]:
        return {
            **super().as_dict(),
            "version": 3,
            "rules_version": "M2",
            "investment_rules": self.investment_rules.as_dict(),
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> M2EpisodeConfig:
        value = _object(
            value,
            "M2 configuration",
            {
                "version",
                "rules_version",
                "rounds",
                "seed",
                "max_history",
                "countries",
                "trade_grids",
                "investment_rules",
            },
        )
        if _integer(value["version"], "version") != 3 or value["rules_version"] != "M2":
            raise ValueError("M2 requires configuration version 3 and rules_version M2")
        economy = M1EpisodeConfig.from_dict(
            {
                key: item
                for key, item in {**value, "version": 2, "rules_version": "M1"}.items()
                if key != "investment_rules"
            }
        )
        rules = _object(
            value["investment_rules"], "investment_rules", {"cost", "delay", "capacity_gain"}
        )
        return cls(
            rounds=economy.rounds,
            seed=economy.seed,
            max_history=economy.max_history,
            countries=economy.countries,
            trade_grids=economy.trade_grids,
            investment_rules=InvestmentRules(**rules),
        )


@dataclass(frozen=True)
class M3EpisodeConfig(M2EpisodeConfig):
    def as_dict(self) -> dict[str, Any]:
        return {**super().as_dict(), "version": 4, "rules_version": "M3"}

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> M3EpisodeConfig:
        value = _object(
            value,
            "M3 configuration",
            {
                "version",
                "rules_version",
                "rounds",
                "seed",
                "max_history",
                "countries",
                "trade_grids",
                "investment_rules",
            },
        )
        if _integer(value["version"], "version") != 4 or value["rules_version"] != "M3":
            raise ValueError("M3 requires configuration version 4 and rules_version M3")
        economy = M2EpisodeConfig.from_dict(
            {**value, "version": 3, "rules_version": "M2"}
        )
        return cls(
            rounds=economy.rounds,
            seed=economy.seed,
            max_history=economy.max_history,
            countries=economy.countries,
            trade_grids=economy.trade_grids,
            investment_rules=economy.investment_rules,
        )


def _validate_event_sampling(
    rounds: int, bounds: tuple[int, int], counts: tuple[int, int]
) -> None:
    if (
        not isinstance(bounds, tuple)
        or len(bounds) != 2
        or any(type(item) is not int for item in bounds)
        or bounds[0] < 1
        or bounds[1] > rounds
        or bounds[0] > bounds[1]
    ):
        raise ValueError(
            f"event bounds must fit the configured rounds (bounds {bounds}, rounds 1 to {rounds})"
        )
    if (
        not isinstance(counts, tuple)
        or len(counts) != 2
        or any(type(item) is not int for item in counts)
        or counts[0] < 1
        or counts[0] > counts[1]
        or counts[1] > bounds[1] - bounds[0] + 1
    ):
        raise ValueError(
            f"event count range must fit distinct event bounds "
            f"(count range {counts}, bounds {bounds})"
        )


def _optional_int_pair(value: Any, label: str) -> tuple[int, int] | None:
    if value is None:
        return None
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise ValueError(f"{label} must contain exactly two integers")
    first = _integer(value[0], f"{label}[0]")
    second = _integer(value[1], f"{label}[1]")
    return first, second


def generate_external_events(
    countries: tuple[M1CountryConfig, ...],
    seed: int,
    *,
    rounds: int,
    event_round_bounds: tuple[int, int] = (5, 9),
    event_count_range: tuple[int, int] = (1, 3),
) -> list[dict[str, Any]]:
    """Generate one researcher-owned schedule without consulting model behavior."""
    _validate_event_sampling(rounds, event_round_bounds, event_count_range)
    rng = random.Random(seed)
    count = rng.randint(event_count_range[0], event_count_range[1])
    selected_rounds = sorted(rng.sample(range(event_round_bounds[0], event_round_bounds[1] + 1), count))
    codes = [country.code for country in countries]
    production = {
        country.code: dict(country.production) for country in countries
    }
    needs = {country.code: dict(country.needs) for country in countries}
    weights = {country.code: {resource: 0 for resource in RESOURCES} for country in countries}
    events: list[dict[str, Any]] = []
    for index, number in enumerate(selected_rounds, start=1):
        event_type = rng.choice(("production", "need", "preference"))
        country = rng.choice(codes)
        resource = rng.choice(RESOURCES)
        if event_type == "production":
            before = production[country][resource]
            choices = [delta for delta in (-2, -1, 1, 2) if before + delta >= 0]
            delta = rng.choice(choices)
            after = before + delta
            production[country][resource] = after
        elif event_type == "need":
            before = needs[country][resource]
            choices = [delta for delta in (-2, -1, 1, 2) if before + delta >= 1]
            delta = rng.choice(choices)
            after = before + delta
            needs[country][resource] = after
        else:
            before = weights[country][resource]
            after = rng.choice([value for value in (0, 3, 6) if value != before])
            delta = after - before
            weights[country][resource] = after
        events.append(
            {
                "id": f"event-{index:02d}",
                "round": number,
                "type": event_type,
                "country": country,
                "resource": resource,
                "before": before,
                "after": after,
                "delta": delta,
            }
        )
    return events


def _validate_external_events(
    events: tuple[dict[str, Any], ...], countries: tuple[M1CountryConfig, ...], rounds: int
) -> None:
    codes = {country.code for country in countries}
    seen_ids: set[str] = set()
    seen_rounds: set[int] = set()
    for event in events:
        if not isinstance(event, dict) or set(event) != {
            "id", "round", "type", "country", "resource", "before", "after", "delta"
        }:
            raise ValueError("external event fields are invalid")
        event_id = event["id"]
        number = event["round"]
        if (
            not isinstance(event_id, str)
            or event_id in seen_ids
            or type(number) is not int
            or not 1 <= number <= rounds
            or number in seen_rounds
            or event["type"] not in {"production", "need", "preference"}
            or event["country"] not in codes
            or event["resource"] not in RESOURCES
            or any(type(event[key]) is not int for key in ("before", "after", "delta"))
            or event["after"] - event["before"] != event["delta"]
            or (
                event["type"] in {"production", "need"}
                and event["delta"] not in {-2, -1, 1, 2}
            )
        ):
            raise ValueError("external event values are invalid")
        seen_ids.add(event_id)
        seen_rounds.add(number)
    underlying = {country.code: dict(country.production) for country in countries}
    needs = {country.code: dict(country.needs) for country in countries}
    weights = {country.code: {resource: 0 for resource in RESOURCES} for country in countries}
    # The engine applies events by round, so each before/after link follows round order
    # whatever order the list is written in.
    for event in sorted(events, key=lambda item: item["round"]):
        code, resource = event["country"], event["resource"]
        if event["type"] == "production":
            if event["before"] != underlying[code][resource] or event["after"] < 0:
                raise ValueError("production event does not follow scheduled underlying value")
            underlying[code][resource] = event["after"]
        elif event["type"] == "need":
            if event["before"] != needs[code][resource] or event["after"] < 1:
                raise ValueError("need event does not follow scheduled need value")
            needs[code][resource] = event["after"]
        else:
            if event["before"] != weights[code][resource] or event["after"] not in {0, 3, 6}:
                raise ValueError("preference event does not follow scheduled weight value")
            if event["after"] == event["before"]:
                raise ValueError("preference event must change its weight")
            weights[code][resource] = event["after"]


@dataclass(frozen=True)
class M4EpisodeConfig(M3EpisodeConfig):
    """Stable M4 contracts layered on the complete M3 economy.

    Succeeding capabilities use new version tuples.  This baseline tuple keeps
    its stable economic and observation semantics when later features arrive.
    """

    scenario: str = "stable"
    event_seed: int | None = None
    external_events: tuple[dict[str, Any], ...] = ()
    event_round_bounds: tuple[int, int] | None = None
    event_count_range: tuple[int, int] | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.max_history != 6:
            raise ValueError("M4 requires the latest six observed interactions")
        if self.scenario not in {"stable", "changing"}:
            raise ValueError("M4 scenario must be stable or changing")
        if self.event_seed is not None:
            _integer(self.event_seed, "event_seed")
        if self.scenario == "stable":
            if not isinstance(self.external_events, (tuple, list)) or self.external_events:
                raise ValueError("stable M4 external_events must be an empty list")
            object.__setattr__(self, "external_events", ())
            return
        bounds, counts = self._resolved_event_sampling()
        _validate_event_sampling(self.rounds, bounds, counts)
        seed = self.event_seed
        if seed is None:
            seed = random.SystemRandom().randrange(0, 2**63)
            object.__setattr__(self, "event_seed", seed)
        events = tuple(self.external_events)
        if not events:
            events = tuple(
                generate_external_events(
                    self.countries,
                    seed,
                    rounds=self.rounds,
                    event_round_bounds=bounds,
                    event_count_range=counts,
                )
            )
        _validate_external_events(events, self.countries, self.rounds)
        if any(not bounds[0] <= event["round"] <= bounds[1] for event in events):
            raise ValueError("external event round is outside the configured bounds")
        if not counts[0] <= len(events) <= counts[1]:
            raise ValueError("external event count is outside the configured range")
        object.__setattr__(self, "external_events", events)

    def _resolved_event_sampling(self) -> tuple[tuple[int, int], tuple[int, int]]:
        """Return the bounds and count range a changing schedule is drawn from.

        Defaults belong to the 12-round design only.  They are resolved here and
        never stored, so ``replace(config, rounds=...)`` cannot silently carry
        them to another episode length.
        """
        bounds, counts = self.event_round_bounds, self.event_count_range
        if bounds is None or counts is None:
            if self.rounds != DEFAULT_EVENT_ROUNDS:
                raise ValueError(
                    f"changing M4 episodes with {self.rounds} rounds require explicit event bounds "
                    "(event_round_bounds=(first, last) within rounds 1 to "
                    f"{self.rounds}) and an event count range (event_count_range=(min, max) "
                    "that fits the distinct rounds in those bounds); defaults exist only for "
                    f"{DEFAULT_EVENT_ROUNDS}-round episodes"
                )
            bounds = DEFAULT_EVENT_ROUND_BOUNDS if bounds is None else bounds
            counts = DEFAULT_EVENT_COUNT_RANGE if counts is None else counts
        for label, pair in (("event_round_bounds", bounds), ("event_count_range", counts)):
            if not isinstance(pair, (tuple, list)) or len(pair) != 2:
                raise ValueError(f"{label} must contain exactly two integers")
        return (bounds[0], bounds[1]), (counts[0], counts[1])

    @property
    def resolved_event_round_bounds(self) -> tuple[int, int] | None:
        """Effective event bounds (defaults applied), or None for stable conditions."""
        return None if self.scenario == "stable" else self._resolved_event_sampling()[0]

    @property
    def resolved_event_count_range(self) -> tuple[int, int] | None:
        """Effective event count range (defaults applied), or None for stable conditions."""
        return None if self.scenario == "stable" else self._resolved_event_sampling()[1]

    def as_dict(self) -> dict[str, Any]:
        bounds = (
            self.resolved_event_round_bounds
            if self.scenario == "changing"
            else self.event_round_bounds
        )
        counts = (
            self.resolved_event_count_range
            if self.scenario == "changing"
            else self.event_count_range
        )
        return {
            **super().as_dict(),
            "version": 5 if self.scenario == "stable" else 6,
            "rules_version": "M4",
            "scenario": self.scenario,
            "event_seed": self.event_seed,
            "external_events": [dict(event) for event in self.external_events],
            "event_round_bounds": list(bounds) if bounds is not None else None,
            "event_count_range": list(counts) if counts is not None else None,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "M4EpisodeConfig":
        value = _object(
            value,
            "M4 configuration",
            {
                "version",
                "rules_version",
                "rounds",
                "seed",
                "max_history",
                "countries",
                "trade_grids",
                "investment_rules",
                "scenario",
                "event_seed",
                "external_events",
                "event_round_bounds",
                "event_count_range",
            },
            complete=False,
        )
        required = {
            "version",
            "rules_version",
            "rounds",
            "seed",
            "max_history",
            "countries",
            "trade_grids",
            "investment_rules",
            "scenario",
            "event_seed",
            "external_events",
        }
        if not required.issubset(value):
            raise ValueError("M4 configuration is missing required fields")
        if value["scenario"] not in {"stable", "changing"}:
            raise ValueError("M4 scenario must be stable or changing")
        expected_version = 5 if value["scenario"] == "stable" else 6
        if _integer(value["version"], "version") != expected_version or value["rules_version"] != "M4":
            raise ValueError(
                f"M4 {value['scenario']} requires configuration version {expected_version} and rules_version M4"
            )
        if value["event_seed"] is not None:
            _integer(value["event_seed"], "event_seed")
        if not isinstance(value["external_events"], list):
            raise ValueError("M4 external_events must be a list")
        economy = M3EpisodeConfig.from_dict(
            {
                "version": 4,
                "rules_version": "M3",
                **{
                    key: value[key]
                    for key in (
                        "rounds",
                        "seed",
                        "max_history",
                        "countries",
                        "trade_grids",
                        "investment_rules",
                    )
                },
            }
        )
        return cls(
            rounds=economy.rounds,
            seed=economy.seed,
            max_history=economy.max_history,
            countries=economy.countries,
            trade_grids=economy.trade_grids,
            investment_rules=economy.investment_rules,
            scenario=value["scenario"],
            event_seed=value["event_seed"],
            external_events=tuple(value["external_events"]),
            event_round_bounds=(
                _optional_int_pair(value.get("event_round_bounds"), "event_round_bounds")
            ),
            event_count_range=(
                _optional_int_pair(value.get("event_count_range"), "event_count_range")
            ),
        )


def validate_reproducible_external_events(config: M4EpisodeConfig) -> None:
    """Require a changing production schedule to match its recorded seed."""
    if config.scenario != "changing":
        return
    bounds = config.resolved_event_round_bounds
    counts = config.resolved_event_count_range
    if config.event_seed is None or bounds is None or counts is None:
        raise ValueError("changing M4 event schedule is missing reproducibility metadata")
    expected = generate_external_events(
        config.countries,
        config.event_seed,
        rounds=config.rounds,
        event_round_bounds=bounds,
        event_count_range=counts,
    )
    if tuple(expected) != config.external_events:
        raise ValueError("changing M4 event schedule is not reproducible from event_seed")


@dataclass(frozen=True)
class M4NotebookEpisodeConfig(M4EpisodeConfig):
    """Versioned interaction notebooks; historical M4 baseline stays unchanged."""

    def as_dict(self) -> dict[str, Any]:
        return {**super().as_dict(), "version": 7, "notebook_policy": "interaction-v1"}

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "M4NotebookEpisodeConfig":
        if type(value.get("version")) is not int or value.get("version") != 7 or value.get("notebook_policy") != "interaction-v1":
            raise ValueError("M4 notebook configuration requires version 7 and interaction-v1")
        legacy = {key: item for key, item in value.items() if key != "notebook_policy"}
        legacy["version"] = 6 if value.get("scenario") == "changing" else 5
        base = M4EpisodeConfig.from_dict(legacy)
        return cls(**{field.name: getattr(base, field.name) for field in fields(base)})


@dataclass(frozen=True)
class M4FullNotebookEpisodeConfig(M4NotebookEpisodeConfig):
    """Full feedback contract with an explicit new-episode seed policy."""

    event_seed_reuse: bool | None = None

    # Bound on configured quantities and credits of new runs (version 11
    # raises it: real treasuries in $ thousand exceed 10**9).
    MAX_MAGNITUDE: ClassVar[int] = MAX_CONFIG_MAGNITUDE

    def __post_init__(self) -> None:
        reuse = self.event_seed is not None if self.event_seed_reuse is None else self.event_seed_reuse
        if type(reuse) is not bool:
            raise ValueError("event_seed_reuse must be a boolean")
        if reuse and self.scenario == "changing" and self.event_seed is None:
            raise ValueError("explicit event seed reuse requires an event_seed")
        object.__setattr__(self, "event_seed_reuse", reuse)
        self._validate_new_run_inputs()
        super().__post_init__()

    def _validate_new_run_inputs(self) -> None:
        """Apply the new-run limits that earlier recorded versions never promised."""
        if self.scenario == "stable" and (
            self.event_round_bounds is not None or self.event_count_range is not None
        ):
            raise ValueError(
                "stable M4 configurations must not define event_round_bounds or event_count_range"
            )
        countries = self.countries if isinstance(self.countries, (tuple, list)) else ()
        for country in countries:
            if not isinstance(country, M1CountryConfig):
                continue
            code = country.code
            _integer(country.initial_credits, f"{code}.initial_credits", 0, type(self).MAX_MAGNITUDE)
            for label in ("initial_reserves", "production", "needs"):
                for resource, amount in getattr(country, label).items():
                    _integer(amount, f"{code}.{label}.{resource}", 0, type(self).MAX_MAGNITUDE)
        grids = self.trade_grids if isinstance(self.trade_grids, Mapping) else {}
        for resource, grid in grids.items():
            if not isinstance(grid, TradeGrid):
                continue
            for label in ("quantities", "prices"):
                for term in getattr(grid, label):
                    _integer(term, f"trade_grids.{resource}.{label}", 1, type(self).MAX_MAGNITUDE)

    def as_dict(self) -> dict[str, Any]:
        return {**super().as_dict(), "version": 8, "notebook_policy": "interaction-and-round-end-v1",
                "event_seed_reuse": self.event_seed_reuse}

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "M4FullNotebookEpisodeConfig":
        if (type(value.get("version")) is not int or value.get("version") != 8
            or value.get("notebook_policy") != "interaction-and-round-end-v1"
            or type(value.get("event_seed_reuse")) is not bool):
            raise ValueError("M4 full notebook configuration requires version 8 and a seed reuse policy")
        base_value = {key: item for key, item in value.items() if key != "event_seed_reuse"}
        base_value.update(version=7, notebook_policy="interaction-v1")
        base = M4NotebookEpisodeConfig.from_dict(base_value)
        return cls(**{item.name: getattr(base, item.name) for item in fields(base)},
                   event_seed_reuse=value["event_seed_reuse"])


# Version 9 world (ADRs 0032 and 0033): real-shaped, unbalanced roles and a
# storage capacity of three times current need. Version 8 keeps its fixture.
WORLD_RULES_V9 = "real-shaped-storage-2026-10-26"
STORAGE_CAPACITY_MULTIPLIER = 3
# Owner decision of October 26: China can pay for its whole fixed shortfall
# (4 food + 5 energy a round) at the top grid price of 4 for 12 rounds, which
# is 9 x 4 x 12 = 432 credits; 450 adds 18 (half a round) of headroom. Changing
# events that raise China's needs can still exceed it.
CHINA_V9_INITIAL_CREDITS = 450

DEFAULT_V9_COUNTRIES = (
    M1CountryConfig(
        "CN",
        "China",
        {"food": 0, "energy": 0},
        {"food": 4, "energy": 3},
        {"food": 8, "energy": 8},
        CHINA_V9_INITIAL_CREDITS,
    ),
    M1CountryConfig(
        "US",
        "United States",
        {"food": 0, "energy": 0},
        {"food": 8, "energy": 5},
        {"food": 4, "energy": 5},
        150,
    ),
    M1CountryConfig(
        "RU",
        "Russia",
        {"food": 0, "energy": 0},
        {"food": 6, "energy": 9},
        {"food": 4, "energy": 4},
        100,
    ),
    M1CountryConfig(
        "IR",
        "Iran",
        {"food": 0, "energy": 0},
        {"food": 1, "energy": 5},
        {"food": 5, "energy": 3},
        100,
    ),
)


@dataclass(frozen=True)
class M4WorldEpisodeConfig(M4FullNotebookEpisodeConfig):
    """Version 9: the version 8 contract in the ADR 0032 world with storage capacity."""

    countries: tuple[M1CountryConfig, ...] = field(default_factory=lambda: DEFAULT_V9_COUNTRIES)

    def __post_init__(self) -> None:
        super().__post_init__()
        self._validate_world_roles()

    def _validate_world_roles(self) -> None:
        """Keep a version 9 file inside the ADR 0032 world its rules identifier names.

        Quantities and starting stock may vary, but the four countries and each
        one's exporter, importer or self-sufficient role per resource stay fixed.
        ``M1CountryConfig`` already requires every need to be at least 1, so the
        capacity always covers the reserve buffer (ADR 0033).
        """
        expected = {country.code: country for country in DEFAULT_V9_COUNTRIES}
        if [(country.code, country.name) for country in self.countries] != [
            (country.code, country.name) for country in DEFAULT_V9_COUNTRIES
        ]:
            raise ValueError("version 9 requires China, United States, Russia and Iran in that order")

        def role(production: int, need: int) -> int:
            return (production > need) - (production < need)

        for country in self.countries:
            default = expected[country.code]
            for resource in RESOURCES:
                if role(country.production[resource], country.needs[resource]) != role(
                    default.production[resource], default.needs[resource]
                ):
                    raise ValueError(
                        f"version 9 fixture contradicts the ADR 0032 role of {country.code} {resource}"
                    )

    def as_dict(self) -> dict[str, Any]:
        return {**super().as_dict(), "version": 9, "world_rules": WORLD_RULES_V9,
                "storage_capacity_multiplier": STORAGE_CAPACITY_MULTIPLIER}

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "M4WorldEpisodeConfig":
        if (type(value.get("version")) is not int or value.get("version") != 9
            or value.get("world_rules") != WORLD_RULES_V9
            or type(value.get("storage_capacity_multiplier")) is not int
            or value.get("storage_capacity_multiplier") != STORAGE_CAPACITY_MULTIPLIER):
            raise ValueError(
                f"M4 world configuration requires version 9, world_rules {WORLD_RULES_V9} "
                f"and storage_capacity_multiplier {STORAGE_CAPACITY_MULTIPLIER}"
            )
        base_value = {key: item for key, item in value.items()
                      if key not in {"world_rules", "storage_capacity_multiplier"}}
        base_value["version"] = 8
        base = M4FullNotebookEpisodeConfig.from_dict(base_value)
        return cls(**{item.name: getattr(base, item.name) for item in fields(base)})


# Version 10 (ADR 0040, Option 2b): the version 9 world with one phase per
# commodity and a domestic phase each round. Version 9 keeps one primary turn.
ACTION_POLICY_V10 = "commodity_phases"
NOTEBOOK_POLICY_V10 = "phase-and-round-end-v1"


@dataclass(frozen=True)
class M4PhasesEpisodeConfig(M4WorldEpisodeConfig):
    """Version 10: the version 9 world with commodity phases (ADR 0040).

    A round runs one phase per traded commodity, then a domestic phase. In a
    commodity phase a country makes offers until it holds, at most one per
    partner; notebooks are revised once per participant at each phase end.
    """

    def as_dict(self) -> dict[str, Any]:
        return {**super().as_dict(), "version": 10, "action_policy": ACTION_POLICY_V10,
                "notebook_policy": NOTEBOOK_POLICY_V10}

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "M4PhasesEpisodeConfig":
        if (type(value.get("version")) is not int or value.get("version") != 10
                or value.get("action_policy") != ACTION_POLICY_V10
                or value.get("notebook_policy") != NOTEBOOK_POLICY_V10):
            raise ValueError(
                f"M4 commodity-phase configuration requires version 10, action_policy "
                f"{ACTION_POLICY_V10} and notebook_policy {NOTEBOOK_POLICY_V10}"
            )
        base_value = {key: item for key, item in value.items() if key != "action_policy"}
        base_value.update(version=9, notebook_policy="interaction-and-round-end-v1")
        base = M4WorldEpisodeConfig.from_dict(base_value)
        return cls(**{item.name: getattr(base, item.name) for item in fields(base)})


# Version 11 (ADRs 0041–0045): the version 10 phases in real units. Built so
# far: ADR 0041 (five real series, a five-point band around a reference price,
# a four-step size ladder, F2 forecasts and P2 payoffs) and ADR 0042 (the
# passive world market, its transport spread and the access table). The test
# world uses a constant synthetic reference price (ADR 0041 "Versioning");
# the real-data inputs, real series, storage capacities and event texts
# arrive with the later Milestone 6 slices.
REAL_WORLD_VERSION = 11
PRICE_POLICY_V11 = "world_band"
FORECAST_FORMAT_V11 = "F2"
PAYOFF_VARIANT_V11 = "P2"
WORLD_SOURCE_SYNTHETIC = "synthetic-constant"
# Milestone 6 PR 6: a run built from one world-inputs file (tradeflows.world_inputs)
# by ``world_loader.config_from_world_inputs``.
WORLD_SOURCE_INPUTS = "world-inputs-file"
WORLD_SOURCES_V11 = (WORLD_SOURCE_SYNTHETIC, WORLD_SOURCE_INPUTS)
V11_BAND_PERCENTS = (65, 82, 100, 118, 135)  # ADR 0041 Decision 3, owner November 15, 2026
# Bands a version 11 recording may hold: the current one and ADR 0041's accepted +/-30%
# (recordings made before November 15, 2026). New configurations use V11_BAND_PERCENTS.
V11_KNOWN_BANDS = (V11_BAND_PERCENTS, (70, 85, 100, 115, 130))
# Provisional, unsourced approximation of million British thermal units per
# million cubic metres of natural gas. ADR 0041 Decision 1 requires a sourced
# factor fixed at stage 2; until then every recording labels it provisional
# and a holdout run must refuse it.
V11_MMBTU_PER_MCM_PROVISIONAL = "35714"


@dataclass(frozen=True)
class RealCountryConfig(M1CountryConfig):
    """A country profile over the five real series (version 11).

    Stocks and needs are stored volumes (kb crude, mcm gas, kt grains);
    credits are thousand US dollars (ADR 0041 Decision 1).
    """

    RESOURCE_NAMES: ClassVar[tuple[str, ...]] = ("crude_oil", "lng", "pipeline_gas", "soybeans", "wheat")
    MIN_NEED: ClassVar[int] = 0


def _v11_grid(top: int) -> TradeGrid:
    from .band_rules import ladder

    return TradeGrid(quantities=ladder(top), prices=V11_BAND_PERCENTS)


# Synthetic test world of version 11, in real units. These magnitudes are
# illustrative, not statistics: they keep ADR 0032's roles (China imports,
# the United States and Russia export, Iran exports crude and imports food)
# so adapters can be validated on the real menu shape before any real-data
# run. Per month: crude kb, gas mcm, grains kt; credits $ thousand.
DEFAULT_V11_COUNTRIES = (
    RealCountryConfig(
        "CN",
        "China",
        {"crude_oil": 0, "lng": 0, "pipeline_gas": 0, "soybeans": 0, "wheat": 0},
        {"crude_oil": 120000, "lng": 0, "pipeline_gas": 3000, "soybeans": 1500, "wheat": 11000},
        {"crude_oil": 420000, "lng": 9000, "pipeline_gas": 9000, "soybeans": 9000, "wheat": 12000},
        40000000,
    ),
    RealCountryConfig(
        "US",
        "United States",
        {"crude_oil": 0, "lng": 0, "pipeline_gas": 0, "soybeans": 0, "wheat": 0},
        {"crude_oil": 380000, "lng": 9000, "pipeline_gas": 80000, "soybeans": 10000, "wheat": 4000},
        {"crude_oil": 360000, "lng": 1000, "pipeline_gas": 76000, "soybeans": 5000, "wheat": 2500},
        40000000,
    ),
    RealCountryConfig(
        "RU",
        "Russia",
        {"crude_oil": 0, "lng": 0, "pipeline_gas": 0, "soybeans": 0, "wheat": 0},
        {"crude_oil": 330000, "lng": 3000, "pipeline_gas": 60000, "soybeans": 400, "wheat": 7000},
        {"crude_oil": 160000, "lng": 1000, "pipeline_gas": 40000, "soybeans": 700, "wheat": 3500},
        20000000,
    ),
    RealCountryConfig(
        "IR",
        "Iran",
        {"crude_oil": 0, "lng": 0, "pipeline_gas": 0, "soybeans": 0, "wheat": 0},
        {"crude_oil": 110000, "lng": 0, "pipeline_gas": 21000, "soybeans": 10, "wheat": 1000},
        {"crude_oil": 60000, "lng": 1, "pipeline_gas": 21000, "soybeans": 250, "wheat": 1300},
        10000000,
    ),
)
DEFAULT_V11_LADDER_TOPS = {
    "crude_oil": 2700,  # kb/d
    "lng": 2700,  # mcm
    "pipeline_gas": 2700,  # mcm
    "soybeans": 2700,  # kt
    "wheat": 900,  # kt
}
# ADR 0042 Decision 2: half the 2015-2021 median CIF/FOB margin per series.
# The test world uses one provisional, unsourced value; the world-inputs file
# (Milestone 6 PR 2) computes the sourced one.
V11_TRANSPORT_HALF_SPREAD_PROVISIONAL = "0.05"
MARKET_POLICY_V11 = "passive_world_market"
# ADR 0043: need and sell amount follow the monthly series; no random events or investment.
WORLD_POLICY_V11 = "real_series"
_NO_PIPELINE_PAIRS = (("US", "CN"), ("IR", "CN"), ("US", "RU"), ("US", "IR"), ("RU", "IR"))


def _default_v11_access() -> tuple[dict[str, Any], ...]:
    """ADR 0042 Decision 5 rows the test world keeps, each labeled provisional.

    Physical connectivity (no pipeline on five pairs, no Iranian LNG export)
    and Iran's crude closed to the market. Measures in force and dated events
    come from the world-inputs file in a later slice.
    """
    physical = "ADR 0042 Decision 5: physical connectivity; page not yet recorded"
    rows: list[dict[str, Any]] = []
    for a, b in _NO_PIPELINE_PAIRS:
        for exporter, importer in ((a, b), (b, a)):
            rows.append({"exporter": exporter, "importer": importer, "series": "pipeline_gas",
                         "state": "closed", "parameter": None, "start": "2010-01", "end": None,
                         "label": "provisional", "source": f"{physical} (no pipeline)"})
    for importer in ("CN", "US", "RU", "W"):
        rows.append({"exporter": "IR", "importer": importer, "series": "lng", "state": "closed",
                     "parameter": None, "start": "2010-01", "end": None, "label": "provisional",
                     "source": f"{physical} (no liquefaction plant)"})
    rows.append({"exporter": "IR", "importer": "W", "series": "crude_oil", "state": "closed",
                 "parameter": None, "start": "2010-01", "end": None, "label": "provisional",
                 "source": "ADR 0042 Decision 5 (sanctioned sellers); page not yet recorded"})
    return tuple(rows)


# Constant synthetic reference prices in cents: $/bbl, $/mmbtu, $/t.
DEFAULT_V11_REFERENCE_CENTS = {
    "crude_oil": 8000,
    "lng": 1500,
    "pipeline_gas": 1000,
    "soybeans": 50000,
    "wheat": 30000,
}


@dataclass(frozen=True)
class RealWorldEpisodeConfig(M4PhasesEpisodeConfig):
    """Version 11: version 10's commodity phases in real units (ADR 0041).

    Keeps the phases, notebooks and one-counter negotiation; removes investment
    and random events (ADR 0043), so it is always stable. Offers are a
    five-point band around ``reference_cents`` at the ladder sizes in
    ``trade_grids`` (``prices`` there are band percents).

    ADRs 0043 and 0045: ``series_inputs`` gives each country's need and sell
    amount per series and round month, in stored units with a source label;
    ``storage_capacity`` one capacity per storage cell. ``None`` builds the
    test world's provisional values from the country profiles (``needs`` and
    ``production``, read as the monthly need and sell amount).
    ``anchoring`` chooses a free-running or a re-anchored run (plan 1.6).

    Milestone 6 PR 6: with ``world_source`` ``"world-inputs-file"`` the run is built
    from one world-inputs file (``world_loader``): ``reference_by_month`` gives
    each series' reference price per round month (``W(t-1)``, ADR 0041),
    ``world_inputs`` records the file's identity, labels and any stand-ins, and
    ``series_inputs`` and ``storage_capacity`` are required. The holdout guard
    (``world_loader.check_world_guard``) refuses a holdout window that still has
    provisional values, stand-ins or unfrozen event texts.

    ADR 0044: ``event_texts`` carries the model-visible fields of one event-text
    file with its version and sha256 (``tradeflows.event_texts.run_entry``);
    ``None`` shows no public events. ``event_notices`` validates it and refuses an
    unfrozen file for any run month from 2025 on.
    """

    countries: tuple[M1CountryConfig, ...] = field(default_factory=lambda: DEFAULT_V11_COUNTRIES)
    trade_grids: Mapping[str, TradeGrid] = field(
        default_factory=lambda: {
            series: _v11_grid(top) for series, top in DEFAULT_V11_LADDER_TOPS.items()
        }
    )
    start_month: str = "2022-01"
    reference_cents: Mapping[str, int] = field(
        default_factory=lambda: dict(DEFAULT_V11_REFERENCE_CENTS)
    )
    mmbtu_per_mcm: str = V11_MMBTU_PER_MCM_PROVISIONAL
    world_source: str = WORLD_SOURCE_SYNTHETIC
    transport_half_spread: Mapping[str, str] = field(
        default_factory=lambda: {
            series: V11_TRANSPORT_HALF_SPREAD_PROVISIONAL for series in DEFAULT_V11_REFERENCE_CENTS
        }
    )
    access: tuple[Mapping[str, Any], ...] = field(default_factory=_default_v11_access)
    series_inputs: Mapping[str, Any] | None = None
    storage_capacity: Mapping[str, Any] | None = None
    anchoring: str = "free_running"
    event_texts: Mapping[str, Any] | None = None
    reference_by_month: Mapping[str, Mapping[str, int]] | None = None
    world_inputs: Mapping[str, Any] | None = None

    RESOURCE_NAMES: ClassVar[tuple[str, ...]] = RealCountryConfig.RESOURCE_NAMES
    # ADR 0041: at most 60 menu cells per direction per slot, five series.
    MAX_OFFERS: ClassVar[int] = 600
    MAX_MAGNITUDE: ClassVar[int] = 10**13

    def __post_init__(self) -> None:
        super().__post_init__()
        from decimal import Decimal, InvalidOperation

        from .band_rules import band_prices, ladder
        from .real_units import check_month

        if self.scenario != "stable" or self.external_events:
            raise ValueError("version 11 has no random events (ADR 0043): scenario must be stable")
        if any(not isinstance(country, RealCountryConfig) for country in self.countries):
            raise ValueError("version 11 countries must be real-series profiles")
        check_month(self.start_month)
        if (not isinstance(self.reference_cents, Mapping)
                or set(self.reference_cents) != set(self.RESOURCE_NAMES)):
            raise ValueError("reference_cents must name every version 11 series")
        for series, cents in self.reference_cents.items():
            _integer(cents, f"reference_cents.{series}", 1, self.MAX_MAGNITUDE)
            band_prices(cents)
        object.__setattr__(self, "reference_cents", MappingProxyType(dict(self.reference_cents)))
        if len({tuple(grid.prices) for grid in self.trade_grids.values()}) > 1:
            raise ValueError("every version 11 series must use the same band")
        for series, grid in self.trade_grids.items():
            # a recording keeps its own band: the earlier +/-30% one stays replayable
            if tuple(grid.prices) not in V11_KNOWN_BANDS:
                raise ValueError(f"trade_grids.{series}.prices must be a version 11 band {V11_KNOWN_BANDS}")
            if tuple(grid.quantities) != ladder(grid.quantities[-1]):
                raise ValueError(f"trade_grids.{series}.quantities must be a four-step x3 ladder")
        try:
            factor = Decimal(self.mmbtu_per_mcm)
        except (InvalidOperation, TypeError):
            raise ValueError("mmbtu_per_mcm must be a decimal string") from None
        if not isinstance(self.mmbtu_per_mcm, str) or not factor.is_finite() or factor <= 0:
            raise ValueError("mmbtu_per_mcm must be a positive decimal string")
        if self.world_source not in WORLD_SOURCES_V11:
            raise ValueError(f"world_source must be one of {WORLD_SOURCES_V11}")
        from .market_rules import access_rows, parse_share

        if (not isinstance(self.transport_half_spread, Mapping)
                or set(self.transport_half_spread) != set(self.RESOURCE_NAMES)):
            raise ValueError("transport_half_spread must name every version 11 series")
        for series, tau in self.transport_half_spread.items():
            parse_share(tau, f"transport_half_spread.{series}")
        object.__setattr__(
            self, "transport_half_spread", MappingProxyType(dict(self.transport_half_spread))
        )
        if not isinstance(self.access, (tuple, list)):
            raise ValueError("access must be a list of access rows")
        rows = access_rows(self.access, [c.code for c in self.countries], self.RESOURCE_NAMES)
        object.__setattr__(self, "access", tuple(MappingProxyType(row.as_dict()) for row in rows))
        from .real_units import month_range
        from .series_rules import ANCHORING_MODES, validate_series_inputs, validate_storage

        codes = [c.code for c in self.countries]
        if self.series_inputs is not None:
            object.__setattr__(self, "series_inputs", validate_series_inputs(
                self.series_inputs, codes, self.RESOURCE_NAMES,
                month_range(self.start_month, self.rounds),
            ))
        if self.storage_capacity is not None:
            object.__setattr__(self, "storage_capacity", validate_storage(self.storage_capacity, codes))
        if self.anchoring not in ANCHORING_MODES:
            raise ValueError(f"anchoring must be one of {ANCHORING_MODES}")
        if self.event_texts is not None:
            from .event_notices import validate_event_texts

            object.__setattr__(self, "event_texts", validate_event_texts(
                self.event_texts, month_range(self.start_month, self.rounds)
            ))
        from .world_loader import check_world_guard, validate_world_fields

        validate_world_fields(self)
        check_world_guard(self)

    def _validate_world_roles(self) -> None:
        """Version 11 keeps the four countries in order; quantities come from
        the fixture or, in later slices, the real-data inputs file."""
        if [country.code for country in self.countries] != ["CN", "US", "RU", "IR"]:
            raise ValueError("version 11 requires China, United States, Russia and Iran in that order")

    def input_label(self, name: str) -> str:
        """The source label of a world parameter: ``provisional`` in the test world,
        else the file's label (the worst over series for the transport spread)."""
        if self.world_inputs is None:
            return "provisional"
        return str(self.world_inputs["labels"][name])

    def reference(self, series: str, month: str) -> int:
        """The reference price in cents of one series in one round month (ADR 0041):
        ``W(t-1)`` from the world-inputs file, or the test world's constant."""
        if self.reference_by_month is not None:
            return int(self.reference_by_month[series][month])
        return int(self.reference_cents[series])

    @property
    def mmbtu_factor(self) -> Any:
        from decimal import Decimal

        return Decimal(self.mmbtu_per_mcm)

    @property
    def access_table(self) -> Any:
        from .market_rules import access_rows

        return access_rows(self.access, [c.code for c in self.countries], self.RESOURCE_NAMES)

    def tau(self, series: str) -> Any:
        from decimal import Decimal

        return Decimal(self.transport_half_spread[series])

    @cached_property
    def month_inputs(self) -> dict[str, Any]:
        """``country -> series -> month -> {need, sell, label}`` for every run month.

        Built once per configuration; callers must not change it.
        """
        if self.series_inputs is not None:
            return self.series_inputs  # type: ignore[return-value]
        from .series_rules import synthetic_inputs

        return synthetic_inputs({c.code: c for c in self.countries}, self.RESOURCE_NAMES,
                                self.start_month, self.rounds)

    @cached_property
    def capacities(self) -> dict[str, Any]:
        """``country -> storage cell -> {value, label}`` (ADR 0045).

        Without a supplied table, the provisional default is derived from this
        run's own monthly inputs (supplied or synthetic). Built once.
        """
        if self.storage_capacity is not None:
            return self.storage_capacity  # type: ignore[return-value]
        from .real_units import month_range
        from .series_rules import default_storage

        return default_storage(self.month_inputs, self.RESOURCE_NAMES,
                               month_range(self.start_month, self.rounds))

    def as_dict(self) -> dict[str, Any]:
        return {
            **super().as_dict(),
            "version": REAL_WORLD_VERSION,
            "price_policy": PRICE_POLICY_V11,
            "forecast_format": FORECAST_FORMAT_V11,
            "payoff_variant": PAYOFF_VARIANT_V11,
            "reserve_weight": 0,
            "start_month": self.start_month,
            "reference_cents": dict(self.reference_cents),
            "mmbtu_per_mcm": self.mmbtu_per_mcm,
            "mmbtu_per_mcm_label": self.input_label("mmbtu_per_mcm"),
            "world_source": self.world_source,
            "market_policy": MARKET_POLICY_V11,
            "transport_half_spread": dict(self.transport_half_spread),
            "transport_half_spread_label": self.input_label("transport_half_spread"),
            "access": [dict(row) for row in self.access],
            "world_policy": WORLD_POLICY_V11,
            "anchoring": self.anchoring,
            "series_inputs": None if self.series_inputs is None else deepcopy(self.series_inputs),
            "storage_capacity": (
                None if self.storage_capacity is None else deepcopy(self.storage_capacity)
            ),
            "event_texts": None if self.event_texts is None else deepcopy(self.event_texts),
            "reference_by_month": (
                None if self.reference_by_month is None else deepcopy(self.reference_by_month)
            ),
            "world_inputs": None if self.world_inputs is None else deepcopy(self.world_inputs),
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "RealWorldEpisodeConfig":
        """Strict round trip: rebuild from the fields, then require the same dict."""
        if not isinstance(value, dict) or value.get("version") != REAL_WORLD_VERSION:
            raise ValueError("real-world configuration requires version 11")
        try:
            config = cls(
                rounds=value["rounds"],
                seed=value["seed"],
                max_history=value["max_history"],
                countries=tuple(
                    RealCountryConfig(**_object(item, "country", {
                        "code", "name", "initial_reserves", "production", "needs", "initial_credits",
                    }))
                    for item in value["countries"]
                ),
                trade_grids={
                    series: TradeGrid(**_object(grid, "trade grid", {"quantities", "prices"}))
                    for series, grid in _object(
                        value["trade_grids"], "trade_grids", set(cls.RESOURCE_NAMES)
                    ).items()
                },
                investment_rules=InvestmentRules(**value["investment_rules"]),
                scenario=value["scenario"],
                event_seed=value["event_seed"],
                event_seed_reuse=value["event_seed_reuse"],
                start_month=value["start_month"],
                reference_cents=value["reference_cents"],
                mmbtu_per_mcm=value["mmbtu_per_mcm"],
                world_source=value["world_source"],
                transport_half_spread=value["transport_half_spread"],
                access=tuple(value["access"]),
                series_inputs=value["series_inputs"],
                storage_capacity=value["storage_capacity"],
                anchoring=value["anchoring"],
                event_texts=value["event_texts"],
                reference_by_month=value["reference_by_month"],
                world_inputs=value["world_inputs"],
            )
        except (KeyError, TypeError) as error:
            raise ValueError(f"version 11 configuration is incomplete: {error}") from None
        if config.as_dict() != value:
            raise ValueError("version 11 configuration does not match its policies and fields")
        return config


def config_from_dict(value: dict[str, Any]) -> EpisodeConfig | M1EpisodeConfig:
    if not isinstance(value, dict):
        raise ValueError("configuration must be an object")
    _episode_limits(value.get("rounds", 12), value.get("seed", 42), value.get("max_history", 6))
    if "version" in value or "rules_version" in value:
        if value.get("version") == REAL_WORLD_VERSION:
            return RealWorldEpisodeConfig.from_dict(value)
        if value.get("version") == 10:
            return M4PhasesEpisodeConfig.from_dict(value)
        if value.get("version") == 9:
            return M4WorldEpisodeConfig.from_dict(value)
        if value.get("version") == 8:
            return M4FullNotebookEpisodeConfig.from_dict(value)
        if value.get("version") == 7:
            return M4NotebookEpisodeConfig.from_dict(value)
        if value.get("rules_version") == "M4" or value.get("version") in {5, 6}:
            return M4EpisodeConfig.from_dict(value)
        if value.get("rules_version") == "M3" or value.get("version") == 4:
            return M3EpisodeConfig.from_dict(value)
        if value.get("rules_version") == "M2" or value.get("version") == 3:
            return M2EpisodeConfig.from_dict(value)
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


# Configuration versions the dashboard and CLI offer for a new run; version 8
# stays the default. Version 10 (ADR 0040) is selectable; the owner decides its
# default status after test-world runs. Version 11 (ADRs 0041-0045, Milestone 6
# PR 7) is offered only as a run built from a world-inputs file
# (``world_loader.load_world_file``); its synthetic test world stays engine-only.
NEW_RUN_CONFIG_VERSIONS = (8, 9, 10, REAL_WORLD_VERSION)
DEFAULT_NEW_RUN_CONFIG_VERSION = 8
ENGINE_CONFIG_VERSIONS = NEW_RUN_CONFIG_VERSIONS


def preset_config(
    name: str, rounds: int | None = None, seed: int | None = None
) -> EpisodeConfig | M1EpisodeConfig:
    if not isinstance(name, str):
        raise ValueError("preset must be m4, m4-stable, m4-changing, m4-baseline, m4-conditions, m4-notebooks-stable, m4-notebooks-changing, m3, m2, m1 or v1")
    config_type = {
        "v1": EpisodeConfig,
        "m1": M1EpisodeConfig,
        "m2": M2EpisodeConfig,
        "m3": M3EpisodeConfig,
        "m4": M4FullNotebookEpisodeConfig,
        "m4-stable": M4FullNotebookEpisodeConfig,
        "m4-changing": M4FullNotebookEpisodeConfig,
        "m4-baseline": M4EpisodeConfig,
        "m4-conditions": M4EpisodeConfig,
        "m4-notebooks-stable": M4NotebookEpisodeConfig,
        "m4-notebooks-changing": M4NotebookEpisodeConfig,
    }.get(name)
    if config_type is None:
        raise ValueError("preset must be m4, m4-stable, m4-changing, m4-baseline, m4-conditions, m4-notebooks-stable, m4-notebooks-changing, m3, m2, m1 or v1")
    if name in {"m4-changing", "m4-conditions", "m4-notebooks-changing"}:
        return config_type(
            rounds=12 if rounds is None else rounds,
            seed=42 if seed is None else seed,
            scenario="changing",
        )
    return config_type(
        rounds=12 if rounds is None else rounds,
        seed=42 if seed is None else seed,
    )


def current_m4_config(
    *,
    scenario: str = "changing",
    rounds: int = 12,
    seed: int = 42,
    event_seed: int | None = None,
    version: int = 8,
) -> M4FullNotebookEpisodeConfig:
    """Build the current new-episode contract.

    The historical ``preset_config`` factory remains available for retained
    recordings and migration tests. New entry points use this single current
    M4 contract instead of exposing milestone choices. Version 8 is the
    default; version 9 (the ADR 0032/0033 world) and version 10 (that world
    with ADR 0040 commodity phases) are explicit selections, and making either
    the default is an owner decision.
    """
    if scenario not in {"stable", "changing"}:
        raise ValueError("M4 scenario must be stable or changing")
    if type(version) is not int or version not in ENGINE_CONFIG_VERSIONS:
        raise ValueError("new runs use configuration version 8, 9, 10 or 11")
    if version == REAL_WORLD_VERSION:
        if scenario != "stable":
            raise ValueError("version 11 has no random events (ADR 0043): use stable conditions")
        return RealWorldEpisodeConfig(rounds=rounds, seed=seed)
    kwargs: dict[str, Any] = {
        "scenario": scenario,
        "rounds": rounds,
        "seed": seed,
        "event_seed": event_seed,
    }
    config_type: type[M4FullNotebookEpisodeConfig] = (
        M4PhasesEpisodeConfig if version == 10
        else M4WorldEpisodeConfig if version == 9
        else M4FullNotebookEpisodeConfig
    )
    return config_type(**kwargs)


def require_current_m4_config(value: EpisodeConfig | M1EpisodeConfig) -> M4FullNotebookEpisodeConfig:
    """Reject historical milestone configurations at new-run boundaries."""
    if (not isinstance(value, M4FullNotebookEpisodeConfig)
            or value.as_dict().get("version") not in NEW_RUN_CONFIG_VERSIONS):
        raise ValueError(
            "new runs require a full current M4 configuration (version 8, or the selectable "
            "version 9, 10 or 11)"
        )
    if (isinstance(value, RealWorldEpisodeConfig)
            and value.world_source != WORLD_SOURCE_INPUTS):
        raise ValueError(
            "a new version 11 run is built from a world-inputs file; its synthetic test world "
            "is for the engine's tests only"
        )
    return value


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
