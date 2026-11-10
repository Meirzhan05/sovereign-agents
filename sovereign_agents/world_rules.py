"""Version 9 observation fields: real-country notice and own storage capacity.

ADR 0032 and rulebook proposal E1 reword the synthetic-data notice so a
country model is not told to ignore what it learned about its country. ADR
0033 adds one sentence of public storage rule text and the country's own
capacity, with no precomputed hints (rulebook E3). Versions 2-8 keep their
recorded observations; the trace validator restores their legacy shape before
economic reconstruction.
"""

from __future__ import annotations

from typing import Any

from .config import RESOURCES, STORAGE_CAPACITY_MULTIPLIER
from .m1_inputs import _exact

LEGACY_SYNTHETIC_DATA_NOTICE = "Country names are case-study labels, not calibrated government models."
WORLD_SYNTHETIC_DATA_NOTICE = (
    "The countries are real; the quantities, prices and rules of this world are simplified "
    "synthetic values, not real statistics."
)
STORAGE_RULE = (
    "At round end, after consumption, stock of a resource above the country's storage capacity "
    f"({STORAGE_CAPACITY_MULTIPLIER} x its current need) is discarded."
)


def storage_capacity(
    needs: dict[str, int], resources: tuple[str, ...] = RESOURCES
) -> dict[str, int]:
    return {resource: STORAGE_CAPACITY_MULTIPLIER * needs[resource] for resource in resources}


def apply_world_observation(value: dict[str, Any]) -> dict[str, Any]:
    """Add the version 9 fields to an economic observation built from own state."""
    value["synthetic_data_notice"] = WORLD_SYNTHETIC_DATA_NOTICE
    value["own_state"]["storage_capacity"] = storage_capacity(value["own_state"]["needs"])
    value["rules"]["storage"] = STORAGE_RULE
    return value


def strip_world_observation(observation: dict[str, Any]) -> dict[str, Any]:
    """Check the version 9 fields and restore the legacy observation shape in place.

    The caller passes its own projection copy, so no further copy is made.
    Capacity must follow the recorded own needs, which economic reconstruction
    then checks against the world; anything else fails closed.
    """
    value = observation
    own = value.get("own_state")
    rules = value.get("rules")
    if (
        value.get("synthetic_data_notice") != WORLD_SYNTHETIC_DATA_NOTICE
        or not isinstance(own, dict)
        or not isinstance(rules, dict)
        or rules.get("storage") != STORAGE_RULE
        or not isinstance(own.get("needs"), dict)
        or set(own["needs"]) != set(RESOURCES)
        or not all(type(own["needs"][resource]) is int for resource in RESOURCES)
        or not _exact(own.get("storage_capacity"), storage_capacity(own["needs"]))
    ):
        raise ValueError("M4 world observation fields are invalid")
    value["synthetic_data_notice"] = LEGACY_SYNTHETIC_DATA_NOTICE
    own.pop("storage_capacity")
    rules.pop("storage")
    return value
