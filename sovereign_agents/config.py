"""Configuration and synthetic v1 fixture values."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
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
