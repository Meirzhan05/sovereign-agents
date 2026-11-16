"""Situation Room: a read-only, story-first view of what each country agent is doing.

Every element is derived from the recorded snapshot. Nothing here calls a model,
advances the engine or invents dialogue: bubbles show only offers, decisions,
messages and stated reasons that the countries actually returned, and settlement
lines show only engine-recorded outcomes.
"""

from __future__ import annotations

import math
from html import escape
from typing import Any

import streamlit as st

from .dashboard import country_name as _name
from .dashboard import round_turns as _round_turns

Snapshot = dict[str, Any]
Turn = dict[str, Any]

# Identity colours are presentation only; they carry no meaning in the simulation.
COUNTRY_COLOURS = {"CN": "#D93F3F", "US": "#3E63DD", "RU": "#8E4EC6", "IR": "#0F9A8A"}
FALLBACK_COLOURS = ("#E5701A", "#0090FF", "#D6409F", "#46A758", "#AD7F58", "#6E56CF")
RESOURCE_COLOURS = {
    "energy": "#E59A0B",
    "food": "#2F9E61",
    # Version 11's five real series (ADR 0041).
    "crude_oil": "#E59A0B",
    "lng": "#3E8FD8",
    "pipeline_gas": "#7B61D1",
    "soybeans": "#2F9E61",
    "wheat": "#B88A2E",
}

STAGE_ACTIVITY = {
    "forecast": "Forecasting how each possible offer will land",
    "select": "Choosing a move from its own forecasts",
    "respond": "Replying to an offer",
    "revise_notebook": "Writing in its private strategy notebook",
}
# The recorded gap of the chosen option itself is exactly zero. Gaps under the
# two-decimal display precision are near-ties and are not shown as a worse pick.
BEST_GAP = 1e-9
VISIBLE_GAP = 0.005


def matches_own_best(gap: float) -> bool:
    """Counted as picking its best option: the best itself or a near-tie, never a worse pick."""
    return gap < VISIBLE_GAP


STAGE_NAMES = {
    "forecast": "forecasting",
    "select": "choosing a move",
    "respond": "its reply",
    "revise_notebook": "a notebook revision",
}


def _stage_name(stage: Any) -> str:
    return STAGE_NAMES.get(str(stage), str(stage or "a request").replace("_", " "))


def _colour(snapshot: Snapshot, code: str) -> str:
    if code in COUNTRY_COLOURS:
        return COUNTRY_COLOURS[code]
    codes = list(snapshot["countries"])
    index = codes.index(code) if code in codes else 0
    return FALLBACK_COLOURS[index % len(FALLBACK_COLOURS)]


def _resources(state: dict[str, Any]) -> tuple[str, ...]:
    return tuple(state["reserves"]) if "reserves" in state else ("energy",)


def _reserve(state: dict[str, Any], resource: str) -> int:
    return int(state["reserves"][resource] if "reserves" in state else state.get("energy", 0))


def _need(state: dict[str, Any], resource: str) -> int:
    return int(state["needs"][resource] if "needs" in state else state.get("need", 0))


def _production(state: dict[str, Any], resource: str) -> int:
    production = state.get("production", 0)
    return int(production[resource] if isinstance(production, dict) else production)


def _text(value: Any) -> str:
    """Escape model-returned text and keep its line breaks without raw newlines.

    A blank line would end the surrounding Markdown HTML block, after which the
    rest of the markup would be parsed as Markdown.
    """
    return "<br>".join(escape(line) for line in str(value).splitlines())


def _avatar(snapshot: Snapshot, code: str, size: str = "") -> str:
    return (
        f'<span class="sr-avatar {size}" style="--c:{_colour(snapshot, code)}" '
        f'title="{escape(_name(snapshot, code))}">{escape(code)}</span>'
    )


def _all_turns(snapshot: Snapshot) -> list[Turn]:
    turns = list(snapshot["turns"])
    current = (snapshot.get("pending") or {}).get("current_turn")
    if current:
        turns.append(current)
    return turns


def _offer(turn: Turn) -> dict[str, Any]:
    action = (turn.get("choice") or {}).get("action_id")
    return dict(turn.get("offers", {}).get(action, {})) if action else {}


def _message(turn: Turn, phase: str) -> str:
    for message in turn.get("messages") or []:
        if message.get("phase") == phase and message.get("text"):
            return str(message["text"])
    return ""


def _is_trade(offer: dict[str, Any]) -> bool:
    return "direction" in offer and offer.get("kind") != "investment"


# Version 11's real series (ADR 0041): amounts in real units, money in $ million.
_REAL_SERIES = ("crude_oil", "lng", "pipeline_gas", "soybeans", "wheat")


def _real(resource: Any) -> bool:
    return resource in _REAL_SERIES


def _real_terms(offer: dict[str, Any], *, short: bool = False) -> str:
    from .report_v11 import money_text, series_name, traded_text

    series = offer["resource"]
    quantity = f"{traded_text(series, offer['quantity'])} {series_name(series).lower()}"
    if short:
        return f"{quantity} · ${offer['payment'] / 1000:,.1f}m"
    return f"{quantity} at {offer.get('point', '')} for {money_text(offer['payment'])}"


def _credits_text(state: dict[str, Any]) -> str:
    if any(_real(resource) for resource in _resources(state)):
        return f"${state.get('credits', 0) / 1000:,.0f}m"
    return f"{state.get('credits', 0)} cr"


def _stock_text(resource: str, value: int) -> str:
    if _real(resource):
        from .report_v11 import stock_text

        return stock_text(resource, value)
    return str(value)


def _trade_phrase(snapshot: Snapshot, offer: dict[str, Any]) -> str:
    resource = offer.get("resource", "energy")
    if _real(resource):
        return _real_terms(offer)
    return (
        f"{offer['quantity']} {resource} for {offer['payment']} credits"
        + (f" ({offer['unit_price']}/unit)" if "unit_price" in offer else "")
    )


def _answering_counter(turn: Turn) -> bool:
    """Whether the initiator is the one replying: a counteroffer awaits its answer."""
    return (turn.get("response") or {}).get("decision") == "COUNTER" and not turn.get(
        "counter_response"
    )


def _responder(turn: Turn) -> str | None:
    """The country replying in the respond stage (the initiator answers a counteroffer)."""
    return turn["actor"] if _answering_counter(turn) else _offer(turn).get("partner")


def active_actor(snapshot: Snapshot) -> tuple[str | None, str | None]:
    """Return the country currently holding the floor and the stage it is in.

    Only a live controller has a request under way. A replay, including one of a
    recording interrupted mid-turn, shows no one as acting unless it stopped on an
    error.
    """
    if snapshot.get("status") == "error":
        error = snapshot.get("error") or {}
        return error.get("country"), error.get("stage")
    if snapshot.get("mode") != "live":
        return None, None
    stage = snapshot.get("stage")
    queue = snapshot.get("notebook_queue") or []
    if stage == "revise_notebook" and queue:
        return queue[0].get("country"), stage
    current = (snapshot.get("pending") or {}).get("current_turn")
    if current and stage in STAGE_ACTIVITY:
        if stage == "respond":
            return _responder(current), stage
        return current["actor"], stage
    return None, None


def country_activity(snapshot: Snapshot, code: str) -> tuple[str, str]:
    """A one-line status (state class, text) describing what a country is doing."""
    status = snapshot.get("status")
    error = snapshot.get("error") or {}
    if status == "error" and error.get("country") == code:
        return "alert", f"Stopped during {_stage_name(error.get('stage'))} — awaiting retry"
    actor, stage = active_actor(snapshot)
    current = (snapshot.get("pending") or {}).get("current_turn")
    if actor == code and stage:
        if stage == "respond" and current:
            if _answering_counter(current):
                partner = _offer(current).get("partner")
                return "live", f"Weighing {_name(snapshot, str(partner))}’s counteroffer"
            return "live", f"Considering {_name(snapshot, current['actor'])}’s offer"
        return "live", STAGE_ACTIVITY[stage]
    if current and stage == "respond" and actor and actor != code and status != "error":
        if code in {current["actor"], _offer(current).get("partner")}:
            return "live", f"Waiting for {_name(snapshot, actor)} to reply"
    latest = next(
        (turn for turn in reversed(snapshot["turns"]) if turn["actor"] == code), None
    )
    if latest is None:
        return "idle", "No moves recorded" if status == "complete" else "Waiting for its first turn"
    return "idle", "Last move: " + move_summary(snapshot, latest)


def move_summary(snapshot: Snapshot, turn: Turn) -> str:
    choice = (turn.get("choice") or {}).get("action_id")
    offer = _offer(turn)
    if not choice:
        return "deciding"
    if choice == "HOLD":
        return "held — no offer"
    if offer.get("kind") == "investment":
        return f"invested {offer.get('cost')} credits in {offer.get('resource')} capacity"
    if not _is_trade(offer):
        return "acted"
    final = turn.get("final_offer") or offer
    partner = _name(snapshot, offer["partner"])
    verb = "bought" if offer["direction"] == "BUY" else "sold"
    prep = "from" if offer["direction"] == "BUY" else "to"
    decision = (turn.get("response") or {}).get("decision")
    if turn.get("executed"):
        return f"{verb} {final['quantity']} {final.get('resource', 'energy')} {prep} {partner}"
    if decision == "REJECT":
        return f"offer to {partner} rejected"
    if decision == "COUNTER":
        return f"{partner} countered; no deal"
    if decision == "ACCEPT":
        return f"deal with {partner} could not settle"
    return f"offered {_trade_phrase(snapshot, offer)} to {partner}"


def forecast_check(turn: Turn) -> tuple[bool, float] | None:
    """Whether the committed forecast for the chosen offer came true, if scorable."""
    probability = turn.get("chosen_probability")
    if probability is None or not _is_trade(_offer(turn)):
        return None
    # Forecasts target the original terms; a settled counteroffer still scores as not executed.
    executed = turn.get("original_executed")
    if executed is None:
        executed = turn.get("executed")
    if executed is None:
        return None
    return bool(executed), float(probability)


def choice_check(turn: Turn) -> float | None:
    """Selection gap against the same-state numerical reference (0 = its best option)."""
    gap = (turn.get("comparator") or {}).get("selection_gap")
    return None if gap is None else float(gap)


def _checks_html(turn: Turn) -> str:
    items = []
    forecast = forecast_check(turn)
    if forecast:
        happened, probability = forecast
        outcome = "went through" if happened else "didn’t go through"
        items.append(
            f'<span class="sr-check" title="Forecast committed before the partner replied; '
            f'it covers the offer as first proposed">Forecast {probability:.0%} · {outcome}</span>'
        )
    gap = choice_check(turn)
    if gap is not None:
        # A small or zero selection gap is valid; only a visible gap is flagged.
        hint = "Judged by the country’s own forecasts, not by what happened"
        if gap <= BEST_GAP:
            text, tone = "Picked its best option", "good"
        elif gap < VISIBLE_GAP:
            text, tone = "Near its best option", ""
        else:
            text, tone = f"Skipped a better option (+{gap:.2f})", "bad"
        items.append(
            f'<span class="{f"sr-check {tone}".strip()}" title="{hint}">{text}</span>'
        )
    return f'<p class="sr-checks">{"".join(items)}</p>' if items else ""


def condition_events(snapshot: Snapshot) -> list[dict[str, Any]]:
    """Condition changes the engine applied, in round order."""
    return sorted(
        (event for event in snapshot.get("events", []) if event.get("type") == "scenario_event"),
        key=lambda event: event.get("round", 0),
    )


def event_text(snapshot: Snapshot, event: dict[str, Any]) -> str:
    """Plain wording of one condition change, e.g. "Iran’s energy need: 3 → 1"."""
    return (
        f"{_name(snapshot, str(event.get('country')))}’s {event.get('resource')} "
        f"{str(event.get('change_type', 'condition')).replace('_', ' ')}: "
        f"{event.get('before')} → {event.get('after')}"
    )


# ---------------------------------------------------------------- header


def header_html(snapshot: Snapshot) -> str:
    status = snapshot.get("status", "ready")
    if status == "error":
        pill = '<span class="sr-pill alert">Paused on an error</span>'
    elif status == "complete":
        pill = '<span class="sr-pill done">Complete</span>'
    elif snapshot.get("mode") == "replay":
        pill = '<span class="sr-pill replay">Replay</span>'
    else:
        pill = '<span class="sr-pill live"><i></i>Live</span>'
    total = int(snapshot.get("config", {}).get("rounds", 0)) or 1
    completed = len(snapshot.get("rounds", []))
    showing = completed if status == "complete" or completed >= total else min(
        int(snapshot.get("round") or completed + 1), total
    )
    ticks = "".join(
        f'<span class="sr-tick{" on" if index < completed else ""}'
        f'{" now" if index == completed and status == "ready" else ""}"></span>'
        for index in range(min(total, 60))
    )
    actor, stage = active_actor(snapshot)
    if actor and stage:
        if status == "error":
            doing = f"stopped during {_stage_name(stage)}"
        elif stage == "respond":
            doing = country_activity(snapshot, actor)[1].lower()  # names whose offer it answers
        else:
            doing = STAGE_ACTIVITY.get(stage, _stage_name(stage)).lower()
        dots = "" if status == "error" else '<span class="sr-dots"><i></i><i></i><i></i></span>'
        floor = (
            f"{_avatar(snapshot, actor, 'sm')}<b>{escape(_name(snapshot, actor))}</b>"
            f"<span>{escape(doing)}</span>{dots}"
        )
    elif status == "complete":
        floor = "<span>All rounds settled</span>"
    else:
        floor = "<span>Waiting for the next round</span>"
    return (
        '<section class="sr-hero"><div class="sr-hero-row">'
        f'<p class="sr-title">Round <em>{showing}</em><span>/ {total}</span></p>'
        f'<div class="sr-floor">{floor}</div>{pill}</div>'
        f'<div class="sr-ticks" aria-label="{completed} of {total} rounds complete">{ticks}</div>'
        "</section>"
    )


# ---------------------------------------------------------------- world map

MAP_W, MAP_H, MAP_CX, MAP_CY, MAP_RX, MAP_RY = 520, 500, 260, 250, 190, 175


def _node_positions(codes: list[str]) -> dict[str, tuple[float, float]]:
    count = max(len(codes), 1)
    positions = {}
    for index, code in enumerate(codes):
        angle = -math.pi / 2 + (2 * math.pi * index) / count
        if count == 4:
            angle += math.pi / 4
        positions[code] = (MAP_CX + MAP_RX * math.cos(angle), MAP_CY + MAP_RY * math.sin(angle))
    return positions


def world_map_html(snapshot: Snapshot, round_number: int) -> str:
    codes = list(snapshot["countries"])
    positions = _node_positions(codes)
    actor, _ = active_actor(snapshot)
    edges: list[str] = []
    labels: list[str] = []
    pair_count: dict[frozenset[str], int] = {}
    placed: list[tuple[float, float]] = []
    for turn in _round_turns(snapshot, round_number):
        offer = _offer(turn)
        if not _is_trade(offer) or offer.get("partner") not in positions:
            continue
        final = turn.get("final_offer") or offer
        seller = turn["actor"] if offer["direction"] == "SELL" else offer["partner"]
        buyer = offer["partner"] if offer["direction"] == "SELL" else turn["actor"]
        key = frozenset((seller, buyer))
        nth = pair_count.get(key, 0)
        pair_count[key] = nth + 1
        (x1, y1), (x2, y2) = positions[seller], positions[buyer]
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1
        ux, uy = dx / length, dy / length
        # Trim to the node edge and bend parallel edges apart.
        sx, sy, ex, ey = x1 + ux * 48, y1 + uy * 48, x2 - ux * 56, y2 - uy * 56
        bend = (30 + 34 * nth) * (1 if seller < buyer else -1)
        cx, cy = (sx + ex) / 2 - uy * bend, (sy + ey) / 2 + ux * bend
        decision = (turn.get("response") or {}).get("decision")
        resource = final.get("resource", "energy")
        if turn.get("executed"):
            state, text = "settled", (
                _real_terms(final, short=True) if _real(resource)
                else f"{final['quantity']} {resource} · {final['payment']} cr"
            )
        elif turn.get("executed") is False or decision == "REJECT":
            state = "failed"
            text = {"COUNTER": "countered", "ACCEPT": "infeasible"}.get(str(decision), "rejected")
        else:
            state, text = "pending", "negotiating"
        edges.append(
            f'<path class="sr-edge {state}" d="M{sx:.1f},{sy:.1f} Q{cx:.1f},{cy:.1f} '
            f'{ex:.1f},{ey:.1f}" style="--r:{RESOURCE_COLOURS.get(resource, "#E59A0B")}" '
            f'marker-end="url(#sr-arrow-{state})"/>'
        )
        mx, my = 0.25 * sx + 0.5 * cx + 0.25 * ex, 0.25 * sy + 0.5 * cy + 0.25 * ey
        while any(abs(mx - px) < 116 and abs(my - py) < 28 for px, py in placed):
            my += 30  # keep pill labels from stacking on each other
        placed.append((mx, my))
        labels.append(
            f'<g class="sr-edge-label {state}" transform="translate({mx:.1f},{my:.1f})">'
            f'<rect x="-56" y="-13" width="112" height="26" rx="13"/>'
            f'<text y="4.5">{escape(text)}</text></g>'
        )
    nodes = []
    for code in codes:
        x, y = positions[code]
        name_y = -76 if y < MAP_CY else 62  # labels sit outside the ring, clear of edges
        nodes.append(
            f'<g class="sr-node{" live" if code == actor else ""}" '
            f'transform="translate({x:.1f},{y:.1f})" style="--c:{_colour(snapshot, code)}">'
            '<circle class="sr-node-pulse" r="44"/><circle class="sr-node-ring" r="40"/>'
            f'<text class="sr-node-code" y="7">{escape(code)}</text>'
            f'<text class="sr-node-name" y="{name_y}">{escape(_name(snapshot, code))}</text>'
            f'<text class="sr-node-credits" y="{name_y + 18}">'
            f'{escape(_credits_text(snapshot["countries"][code]))}</text></g>'
        )
    markers = "".join(
        f'<marker id="sr-arrow-{state}" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="7" '
        f'markerHeight="7" orient="auto-start-reverse"><path d="M0,1 L9,5 L0,9 z" class="{state}"/>'
        "</marker>"
        for state in ("settled", "failed", "pending")
    )
    empty = (
        f'<text class="sr-map-empty" x="{MAP_CX}" y="{MAP_CY + 5}">No offers yet</text>'
        if not edges
        else ""
    )
    return (
        f'<figure class="sr-map"><svg viewBox="0 0 {MAP_W} {MAP_H}" role="img" '
        f'aria-label="Trades between countries in round {round_number}">'
        f"<defs>{markers}</defs>"
        f'<ellipse class="sr-orbit" cx="{MAP_CX}" cy="{MAP_CY}" rx="{MAP_RX}" ry="{MAP_RY}"/>'
        f'{"".join(edges)}{"".join(labels)}{empty}{"".join(nodes)}</svg>'
        '<figcaption><span><i class="settled"></i>Settled, arrow shows goods</span>'
        '<span><i class="failed"></i>No deal</span></figcaption></figure>'
    )


def round_stats_html(snapshot: Snapshot, round_number: int) -> str:
    """One-line summary of a round, counted from recorded turns."""
    turns = _round_turns(snapshot, round_number)
    trades = [turn for turn in turns if _is_trade(_offer(turn))]
    settled = sum(1 for turn in trades if turn.get("executed"))
    # An offer still awaiting its reply has no outcome yet; it is not a failed deal.
    no_deal = sum(1 for turn in trades if turn.get("executed") is False)
    invested = sum(1 for turn in turns if _offer(turn).get("kind") == "investment")
    held = sum(1 for turn in turns if (turn.get("choice") or {}).get("action_id") == "HOLD")
    paid = sum(
        (turn.get("final_offer") or _offer(turn)).get("payment", 0)
        for turn in trades
        if turn.get("executed")
    )
    gaps = [gap for turn in turns if (gap := choice_check(turn)) is not None]
    best = sum(1 for gap in gaps if matches_own_best(gap))
    parts = [
        (len(trades), "offers"),
        (settled, "settled"),
        (no_deal, "no deal"),
        *(
            [(f"${paid / 1000:,.1f}m", "paid")]
            if any(_real(_offer(turn).get("resource")) for turn in trades)
            else [(paid, "credits paid")]
        ),
        *([(invested, "invested")] if invested else []),
        *([(held, "held")] if held else []),
        *([(f"{best}/{len(gaps)}", "best-option picks")] if gaps else []),
    ]
    return (
        '<p class="sr-roundline">'
        + " · ".join(f"<b>{value}</b> {label}" for value, label in parts)
        + "</p>"
    )


# ---------------------------------------------------------------- consoles


def _strip_row(snapshot: Snapshot, code: str) -> str:
    state = snapshot["countries"][code]
    activity_class, activity = country_activity(snapshot, code)
    latest_round = snapshot["rounds"][-1]["countries"].get(code) if snapshot["rounds"] else None
    cells = []
    for resource in _resources(state):
        reserve, need = _reserve(state, resource), _need(state, resource)
        shortfall = 0
        if latest_round:
            short = latest_round.get("shortfall", 0)
            shortfall = int(short[resource] if isinstance(short, dict) else short)
        cells.append(
            f'<span class="sr-stock{" low" if reserve < need else ""}" '
            f'style="--r:{RESOURCE_COLOURS.get(resource, "#999")}"><i></i>{resource.title()} '
            f"<b>{_stock_text(resource, reserve)}</b>/{_stock_text(resource, need)}"
            + (f' <em>−{shortfall} last round</em>' if shortfall else "")
            + "</span>"
        )
    return (
        f'<li class="sr-strip-row {activity_class}" style="--c:{_colour(snapshot, code)}">'
        f'{_avatar(snapshot, code, "sm")}<b class="sr-strip-name">{escape(state.get("name", code))}</b>'
        f'<span class="sr-strip-credits">{escape(_credits_text(state))}</span>'
        f'<span class="sr-strip-stock">{"".join(cells)}</span>'
        f'<span class="sr-strip-doing">{escape(activity)}</span></li>'
    )


def consoles_html(snapshot: Snapshot) -> str:
    """Compact per-country status: credits, stock against need, current activity."""
    return (
        '<ul class="sr-strip" aria-label="Country status">'
        + "".join(_strip_row(snapshot, code) for code in snapshot["countries"])
        + "</ul>"
    )


# ---------------------------------------------------------------- feed


def _decision_chip(decision: str | None) -> str:
    if not decision:
        return ""
    label = {"ACCEPT": "accepts", "REJECT": "rejects", "COUNTER": "counters"}.get(
        decision, decision.lower()
    )
    return f'<span class="sr-decision {decision.lower()}">{escape(label)}</span>'


def _terms(offer: dict[str, Any]) -> str:
    resource = str(offer.get("resource", "energy"))
    if _real(resource):
        return (
            f'<span class="sr-terms" style="--r:{RESOURCE_COLOURS.get(resource, "#999")}">'
            f"{escape(_real_terms(offer, short=True))}</span>"
        )
    return (
        f'<span class="sr-terms" style="--r:{RESOURCE_COLOURS.get(resource, "#999")}">'
        f'{offer["quantity"]} {escape(resource)} · {offer["payment"]} cr</span>'
    )


def _line(
    snapshot: Snapshot, speaker: str, head: str, *, said: str = "", reason: str = "",
    reply: bool = False,
) -> str:
    return (
        f'<div class="sr-line{" reply" if reply else ""}" style="--c:{_colour(snapshot, speaker)}">'
        f"{_avatar(snapshot, speaker, 'sm')}<div>"
        f'<p class="sr-head"><b>{escape(_name(snapshot, speaker))}</b> {head}</p>'
        + (f'<p class="sr-msg">“{_text(said)}”</p>' if said else "")
        + (f'<p class="sr-reason">{_text(reason)}</p>' if reason else "")
        + "</div></div>"
    )


def _typing(snapshot: Snapshot, code: str, text: str, *, reply: bool = False) -> str:
    return _line(
        snapshot, code,
        f'<span class="sr-wait">{escape(text)}<span class="sr-dots"><i></i><i></i><i></i>'
        "</span></span>",
        reply=reply,
    )


def turn_feed_html(snapshot: Snapshot, turn: Turn, position: int, *, live: bool) -> str:
    actor = turn["actor"]
    choice = turn.get("choice") or {}
    action = choice.get("action_id")
    offer = _offer(turn)
    stage = snapshot.get("stage")
    # Typing indicators only while a live controller is actually waiting on a request,
    # not while it is paused on an error.
    waiting = live and snapshot.get("mode") == "live" and snapshot.get("status") != "error"
    parts: list[str] = []
    if not action:
        if waiting:
            doing = "is forecasting" if stage == "forecast" else "is choosing a move"
            parts.append(_typing(snapshot, actor, doing))
    elif action == "HOLD":
        parts.append(_line(snapshot, actor, "holds", reason=choice.get("explanation", "")))
    elif offer.get("kind") == "investment":
        parts.append(
            _line(
                snapshot, actor,
                f"invests <b>{offer.get('cost')} cr</b> in {escape(str(offer.get('resource')))} "
                f"<span class=\"sr-note\">+{offer.get('capacity_gain')}/round from round "
                f"{offer.get('maturity_round')}</span>",
                reason=choice.get("explanation", ""),
            )
        )
    elif _is_trade(offer):
        partner = offer["partner"]
        verb = "buys from" if offer["direction"] == "BUY" else "sells to"
        probability = turn.get("chosen_probability")
        odds = (
            f'<span class="sr-note">{probability:.0%} forecast</span>'
            if probability is not None else ""
        )
        parts.append(
            _line(
                snapshot, actor,
                f"{verb} {escape(_name(snapshot, partner))} {_terms(offer)} {odds}",
                said=_message(turn, "initial_offer"), reason=choice.get("explanation", ""),
            )
        )
        response = turn.get("response")
        if response:
            head = _decision_chip(response.get("decision"))
            if response.get("decision") == "COUNTER" and turn.get("counter_offer"):
                head += " Counteroffer: " + _terms(turn["counter_offer"])
            parts.append(
                _line(
                    snapshot, partner, head, said=_message(turn, "initial_response"),
                    reason=response.get("explanation", ""), reply=True,
                )
            )
            counter_response = turn.get("counter_response")
            if counter_response:
                parts.append(
                    _line(
                        snapshot, actor, _decision_chip(counter_response.get("decision"))
                        + " the counteroffer",
                        said=_message(turn, "counter_response"),
                        reason=counter_response.get("explanation", ""),
                    )
                )
            elif response.get("decision") == "COUNTER" and waiting:
                parts.append(_typing(snapshot, actor, "is weighing the counteroffer"))
        elif waiting:
            parts.append(_typing(snapshot, partner, "is considering the offer", reply=True))
    if turn.get("executed"):
        final = turn.get("final_offer") or offer
        seller = final.get("seller") or (
            actor if offer.get("direction") == "SELL" else offer.get("partner")
        )
        buyer = final.get("buyer") or (
            offer.get("partner") if offer.get("direction") == "SELL" else actor
        )
        parts.append(
            f'<p class="sr-outcome ok">Settled · {escape(_name(snapshot, str(seller)))} → '
            f"{escape(_name(snapshot, str(buyer)))}, "
            + (
                escape(_real_terms(final))
                if _real(final.get("resource"))
                else f"{final['quantity']} {escape(final.get('resource', 'energy'))} "
                f"for {final['payment']} cr"
            )
            + "</p>"
        )
    elif turn.get("executed") is False and _is_trade(offer):
        accepted = "ACCEPT" in {
            (turn.get("response") or {}).get("decision"),
            (turn.get("counter_response") or {}).get("decision"),
        }
        reason = "accepted but not affordable or in stock" if accepted else "no deal"
        parts.append(f'<p class="sr-outcome">Nothing moved · {reason}</p>')
    parts.append(_checks_html(turn))
    error = snapshot.get("error") or {}
    if live and snapshot.get("status") == "error" and error.get("country") in {
        actor, offer.get("partner")
    }:
        parts.append(
            f'<p class="sr-outcome alert">{escape(_name(snapshot, str(error.get("country"))))} '
            f"stopped during {escape(_stage_name(error.get('stage')))}</p>"
        )
    return (
        f'<div class="sr-turn"><p class="sr-turn-no">{position}</p>'
        f'<div class="sr-turn-body">{"".join(parts)}</div></div>'
    )


def _notes_html(snapshot: Snapshot, revisions: list[dict[str, Any]]) -> str:
    if not revisions:
        return ""
    entries = []
    for revision in revisions:
        code = revision["country"]
        notebook = revision.get("notebook") or {}
        trigger = revision.get("trigger") or {}
        if trigger.get("kind") not in {"exchange", "investment"}:
            why = "after round-end results"
        elif trigger.get("actor") == code:
            why = "after its own move"
        else:
            why = f"after {_name(snapshot, str(trigger.get('actor')))}’s move"
        fields = "".join(
            f"<dt>{label}</dt><dd>{_text(notebook[field])}</dd>"
            for field, label in (
                ("beliefs", "Beliefs"), ("plan", "Plan"), ("uncertainties", "Uncertain about")
            )
            if notebook.get(field)
        )
        entries.append(
            f'<details class="sr-note-entry"><summary>{_avatar(snapshot, code, "sm")}'
            f"<b>{escape(_name(snapshot, code))}</b> {escape(why)}"
            f'<small>v{revision.get("version")}</small></summary><dl>{fields}</dl></details>'
        )
    count = len(revisions)
    return (
        f'<details class="sr-notes"><summary>{count} private notebook '
        f'update{"s" if count != 1 else ""}</summary>{"".join(entries)}</details>'
    )


def _round_end_html(snapshot: Snapshot, round_number: int) -> str:
    record = next((item for item in snapshot["rounds"] if item["round"] == round_number), None)
    if not record:
        return ""
    cells = []
    for code, outcome in record["countries"].items():
        shortfall = outcome.get("shortfall", 0)
        short = (
            {key: value for key, value in shortfall.items() if value}
            if isinstance(shortfall, dict)
            else ({"energy": shortfall} if shortfall else {})
        )
        status = (
            '<span class="sr-short">'
            + ", ".join(
                f"−{_stock_text(key, value)} {key.replace('_', ' ')}" if _real(key)
                else f"−{value} {key}"
                for key, value in short.items()
            )
            + "</span>"
            if short
            else '<span class="sr-okay">met</span>'
        )
        cells.append(f"<li>{_avatar(snapshot, code, 'sm')}{status}</li>")
    return f'<div class="sr-round-end"><p>Round end</p><ul>{"".join(cells)}</ul></div>'


def feed_html(snapshot: Snapshot, round_number: int) -> str:
    turns = _round_turns(snapshot, round_number)
    current = (snapshot.get("pending") or {}).get("current_turn")
    items = []
    for event in snapshot.get("events", []):
        if event.get("round") != round_number:
            continue
        if event.get("type") == "scenario_event":
            items.append(
                f'<p class="sr-event"><b>Condition change</b> {escape(event_text(snapshot, event))}'
                f'<small>Only {escape(_name(snapshot, event["country"]))} was told</small></p>'
            )
        elif event.get("type") == "investment_matured":
            project = event.get("project") or {}
            items.append(
                f'<p class="sr-event">{escape(_name(snapshot, event["actor"]))}’s '
                f"{escape(str(project.get('resource')))} investment now produces</p>"
            )
    items.extend(
        turn_feed_html(snapshot, turn, position, live=turn is current)
        for position, turn in enumerate(turns, 1)
    )
    if not turns:
        items.append('<p class="sr-empty">Each offer and reply appears here as it happens.</p>')
    items.append(_round_end_html(snapshot, round_number))
    items.append(
        _notes_html(
            snapshot,
            [
                item for item in snapshot.get("notebook_revisions", [])
                if (item.get("trigger") or {}).get("round") == round_number
            ],
        )
    )
    return f'<section class="sr-feed">{"".join(items)}</section>'


TURN_STEPS = (
    ("Forecast", "Each country rates how likely each possible offer is to go through."),
    ("Choose", "It picks an offer, invests at home or holds. In version 10 it keeps "
               "offering in each commodity, one partner at a time, until it holds."),
    ("Reply", "The partner accepts, rejects or counters once."),
    ("Settle", "The engine moves goods and credits. Unmet needs become shortages."),
)


def welcome_html() -> str:
    avatars = "".join(
        f'<span class="sr-avatar" style="--c:{colour}">{code}</span>'
        for code, colour in COUNTRY_COLOURS.items()
    )
    steps = "".join(
        f'<li><b><i>{index}</i>{escape(title)}</b><span>{escape(text)}</span></li>'
        for index, (title, text) in enumerate(TURN_STEPS, 1)
    )
    return (
        '<section class="sr-hero sr-welcome">'
        f'<div class="sr-welcome-avatars">{avatars}</div>'
        '<p class="sr-welcome-title">Four AI-run countries trade food and energy</p>'
        '<p class="sr-welcome-lead">China, the United States, Russia and Iran are each controlled '
        "by a language model. When conditions shift, do they make poor trades because their "
        "forecasts are wrong, or because they don’t act on their own forecasts?</p>"
        f'<ol class="sr-steps" aria-label="Every turn">{steps}</ol></section>'
    )


# ---------------------------------------------------------------- streamlit


def provider_model_ids(snapshot: Snapshot) -> list[str]:
    """Model IDs the provider returned, the visible evidence of genuine inference.

    Only successful requests carry one; failed requests record the configured ID
    or "engine", which must not be presented as returned by the provider.
    """
    return sorted(
        {
            str(request["model"])
            for request in snapshot.get("requests", [])
            if request.get("status") == "ok" and request.get("model")
        }
    )


def available_rounds(snapshot: Snapshot) -> list[int]:
    """Rounds with at least one recorded or in-progress turn, for the round picker."""
    return sorted({turn["round"] for turn in _all_turns(snapshot)})


def render_welcome() -> None:
    st.markdown(welcome_html(), unsafe_allow_html=True)


def render_situation_overview(snapshot: Snapshot) -> None:
    st.markdown(header_html(snapshot) + consoles_html(snapshot), unsafe_allow_html=True)


def render_round_stage(snapshot: Snapshot, round_number: int) -> None:
    left, right = st.columns([2, 3], gap="medium")
    with left:
        st.markdown(
            world_map_html(snapshot, round_number) + round_stats_html(snapshot, round_number),
            unsafe_allow_html=True,
        )
    with right:
        st.markdown(feed_html(snapshot, round_number), unsafe_allow_html=True)
        st.caption("Reasons are what each country stated, not its private internal reasoning.")


def render_live_situation(snapshot: Snapshot) -> None:
    """Redraw used while a round is being stepped."""
    round_number = int(snapshot.get("round") or 1)
    if not (snapshot.get("pending") or {}) and snapshot.get("rounds"):
        round_number = snapshot["rounds"][-1]["round"]
    render_situation_overview(snapshot)
    render_round_stage(snapshot, round_number)
