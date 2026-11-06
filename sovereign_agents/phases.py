"""Commodity-phase rules of configuration version 10 (ADR 0040, Option 2b).

A round is a sequence of commodity phases, one per traded commodity in the
round's phase order, followed by one domestic phase. Inside a commodity phase
countries take slots in passes, in the phase's country order. A country that
makes an offer gets another slot in the next pass; HOLD (or a skipped slot,
which counts as HOLD) ends its phase. A country starts at most one offer per
partner per commodity per round, so a phase has at most ``n - 1`` passes.

Everything here is a pure function of the configuration and the recorded
slot outcomes, so the engine and the trace validator rebuild the same
schedule from the seed and the round number.
"""

from __future__ import annotations

import random
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from .config import M1EpisodeConfig

DOMESTIC_PHASE = "domestic"
SKIP_NO_LEGAL_TRADE = "no_legal_trade"
SKIP_NO_AFFORDABLE_INVESTMENT = "no_affordable_investment"
SKIP_REASONS = (SKIP_NO_LEGAL_TRADE, SKIP_NO_AFFORDABLE_INVESTMENT)
# Seed label of the commodity base order; the country base order keeps the
# configuration seed's shuffle that every earlier version uses.
_PHASE_SEED_LABEL = "commodity-phases"


@dataclass(frozen=True)
class Slot:
    """One position in a round's slot sequence."""

    round: int
    phase: str
    phase_index: int
    pass_number: int
    actor: str
    country_order: tuple[str, ...]
    phase_order: tuple[str, ...]

    @property
    def slot_id(self) -> str:
        return slot_id(self.round, self.phase, self.pass_number, self.actor)

    @property
    def domestic(self) -> bool:
        return self.phase == DOMESTIC_PHASE


def slot_id(round_number: int, phase: str, pass_number: int, actor: str) -> str:
    """The ADR 0040 slot ID ``round:phase:pass:actor``."""
    return f"{round_number}:{phase}:{pass_number}:{actor}"


def commodities(config: M1EpisodeConfig) -> tuple[str, ...]:
    """Traded commodities in name order, so a recording read back from JSON
    (whose objects have sorted keys) rebuilds the same phase order."""
    return tuple(sorted(config.trade_grids))


def base_country_order(config: M1EpisodeConfig) -> list[str]:
    """The seeded country order every version rotates (``m2_trace._order`` base)."""
    order = [country.code for country in config.countries]
    random.Random(config.seed).shuffle(order)
    return order


def base_phase_order(config: M1EpisodeConfig) -> list[str]:
    """Seeded base order of the commodity phases."""
    order = list(commodities(config))
    random.Random(f"{_PHASE_SEED_LABEL}:{config.seed}").shuffle(order)
    return order


def phase_order(config: M1EpisodeConfig, round_number: int) -> list[str]:
    """Commodity phases of a round: the seeded base order rotated by one per round."""
    order = base_phase_order(config)
    offset = (round_number - 1) % len(order)
    return order[offset:] + order[:offset]


def _rotation(order: list[str], offset: int) -> list[str]:
    offset %= len(order)
    return order[offset:] + order[:offset]


def cycle_position(config: M1EpisodeConfig, round_number: int, commodity: str) -> int:
    """Position of a commodity phase in the balanced cycle of ``2n`` country orders.

    Amended (owner decision, November 6, 2026; ADR 0040): each commodity has
    its own counter, advancing by one per round, so over every ``2n`` rounds
    each commodity sees all ``2n`` orders. Commodities are offset by
    ``floor(2n * i / m)`` for the commodity's index ``i`` in the seeded base
    order, so that in one round they do not all share one order. (An offset of
    ``2n * i`` would be zero modulo the cycle length.)
    """
    count = len(config.countries)
    names = base_phase_order(config)
    offset = (2 * count * names.index(commodity)) // len(names)
    return (round_number - 1 + offset) % (2 * count)


def country_order(config: M1EpisodeConfig, round_number: int, commodity: str) -> list[str]:
    """Country order inside a commodity phase: one balanced cycle per commodity.

    The cycle runs the ``n`` rotations of the seeded base order, then the
    ``n`` rotations of its reverse. Over every ``2n`` rounds each commodity's
    phases see every order once, so in each commodity every country moves
    first twice and every pair of countries precedes each other equally often;
    pooled over commodities the same holds.
    """
    base = base_country_order(config)
    count = len(base)
    k = cycle_position(config, round_number, commodity)
    return _rotation(base, k) if k < count else _rotation(list(reversed(base)), k - count)


def domestic_order(config: M1EpisodeConfig, round_number: int) -> list[str]:
    """Domestic-phase order: today's round rotation of the seeded base order."""
    return _rotation(base_country_order(config), round_number - 1)


def initiated_offer(turn: dict[str, Any]) -> dict[str, Any] | None:
    """The original offer a completed trade slot started, or ``None`` for HOLD or skip."""
    choice = turn.get("choice") or {}
    action = choice.get("action_id")
    if turn.get("skipped") or action in (None, "HOLD"):
        return None
    terms = turn["offers"][action]
    return None if terms.get("kind") == "investment" else terms


def iterate_slots(
    config: M1EpisodeConfig, round_number: int, completed: list[dict[str, Any]]
) -> Iterator[Slot]:
    """Yield the round's slots in order, consuming ``completed`` turns as they match.

    The schedule depends on recorded outcomes only through which slots made an
    offer and to whom, so the generator stops (returns) at the first slot with
    no completed turn: that is the next slot to run. A completed turn that does
    not belong to the yielded slot raises ``ValueError``.
    """
    codes = [country.code for country in config.countries]
    phases = phase_order(config, round_number)
    cursor = 0

    def take(slot: Slot) -> dict[str, Any] | None:
        nonlocal cursor
        if cursor >= len(completed):
            return None
        turn = completed[cursor]
        if turn.get("slot_id") != slot.slot_id:
            raise ValueError("recorded slot does not follow the commodity-phase schedule")
        cursor += 1
        return turn

    for index, commodity in enumerate(phases):
        order = country_order(config, round_number, commodity)
        offered: dict[str, set[str]] = {code: set() for code in codes}
        active = list(order)
        pass_number = 1
        while active:
            following = []
            for actor in active:
                slot = Slot(round_number, commodity, index, pass_number, actor,
                            tuple(order), tuple(phases))
                yield slot
                turn = take(slot)
                if turn is None:
                    return
                offer = initiated_offer(turn)
                if offer is None:
                    continue
                offered[actor].add(offer["partner"])
                if len(offered[actor]) < len(codes) - 1:
                    following.append(actor)
            active = following
            pass_number += 1
    order = domestic_order(config, round_number)
    for actor in order:
        slot = Slot(round_number, DOMESTIC_PHASE, len(phases), 1, actor, tuple(order), tuple(phases))
        yield slot
        if take(slot) is None:
            return
    if cursor != len(completed):
        raise ValueError("recorded slots continue past the round's schedule")


def next_slot(
    config: M1EpisodeConfig, round_number: int, completed: list[dict[str, Any]]
) -> Slot | None:
    """The first slot of the round without a completed turn, or ``None`` at round end."""
    for consumed, slot in enumerate(iterate_slots(config, round_number, completed)):
        if consumed == len(completed):
            return slot
    return None


def blocked_partners(actor: str, commodity: str, turns: Iterable[dict[str, Any]]) -> set[str]:
    """Partners ``actor`` already started an offer to in ``commodity`` this round."""
    result = set()
    for turn in turns:
        offer = initiated_offer(turn)
        if turn["actor"] == actor and offer is not None and offer["resource"] == commodity:
            result.add(offer["partner"])
    return result


def settled_sides(actor: str, commodity: str, turns: Iterable[dict[str, Any]]) -> dict[str, set[str]]:
    """Per partner, the sides (``BUY``/``SELL``) ``actor`` took in settled trades.

    Covers trades in ``commodity`` this round whichever country started them.
    The round-trip rule forbids starting a trade on the opposite side.
    """
    result: dict[str, set[str]] = {}
    for turn in turns:
        offer = initiated_offer(turn)
        if offer is None or offer["resource"] != commodity or turn.get("executed") is not True:
            continue
        initiator, partner = turn["actor"], offer["partner"]
        buyer = initiator if offer["direction"] == "BUY" else partner
        if actor == initiator:
            result.setdefault(partner, set()).add("BUY" if buyer == actor else "SELL")
        elif actor == partner:
            result.setdefault(initiator, set()).add("BUY" if buyer == actor else "SELL")
    return result


def slot_menu(
    actor: str,
    commodity: str,
    offers: dict[str, dict[str, Any]],
    round_turns: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Restrict a full legal menu to one commodity slot.

    Keeps HOLD and the commodity's trades, drops partners the country already
    offered to in this commodity this round, and drops the opposite side of
    any settled trade with a partner in this commodity this round (no round
    trips). Uses only the country's own state and own interactions.
    """
    blocked = blocked_partners(actor, commodity, round_turns)
    sides = settled_sides(actor, commodity, round_turns)
    opposite = {"BUY": "SELL", "SELL": "BUY"}
    result: dict[str, dict[str, Any]] = {}
    for action, terms in offers.items():
        if action == "HOLD":
            result[action] = terms
            continue
        if terms.get("kind") == "investment" or terms.get("resource") != commodity:
            continue
        partner = terms["partner"]
        if partner in blocked:
            continue
        if any(opposite[side] == terms["direction"] for side in sides.get(partner, ())):
            continue
        result[action] = terms
    return result


def domestic_menu(offers: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """HOLD and the affordable investments of the domestic slot."""
    return {
        action: terms for action, terms in offers.items()
        if action == "HOLD" or terms.get("kind") == "investment"
    }


def phase_participants(phase_turns: list[dict[str, Any]], order: Iterable[str]) -> list[str]:
    """Countries in at least one completed interaction of a phase, in phase order."""
    involved: set[str] = set()
    for turn in phase_turns:
        choice = (turn.get("choice") or {}).get("action_id")
        if turn.get("skipped") or choice in (None, "HOLD"):
            continue
        involved.add(turn["actor"])
        terms = turn["offers"][choice]
        if terms.get("kind") != "investment":
            involved.add(terms["partner"])
    return [code for code in order if code in involved]
