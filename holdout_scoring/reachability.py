"""1.1(b)'s reachability diagnostic (ADR 0040; plan 1.1b, re-freeze 1). Not a measure.

- **Bilateral source link** ``s→j`` in series ``k``: the share of importer-months
  in which ``j`` received or made at least one offer on it. An offer is on
  ``s→j`` when ``j`` initiated a buy offer to ``s`` or ``s`` initiated a sell
  offer to ``j`` in that series and month, whatever its outcome (``offers.csv``
  with ``scope`` and ``direction``).
- **``W``** as a source: the share of importer-months in which the market was
  open, limited or closed to the importer in that series, from the access
  table's ``W→j`` rows; every state the table uses is counted.

Months are the test months (README reading 20). Links into ``W`` (US→W crude)
have no importer that receives offers and are not listed.
"""

from __future__ import annotations

from collections.abc import Sequence

from holdout_scoring.forecasts import Offer
from holdout_scoring.inputs import COUNTRIES, WORLD, InputError, Link
from holdout_scoring.measure_inputs import AccessTable
from holdout_scoring.months import TEST_MONTHS
from holdout_scoring.report import over_runs

LABEL = "diagnostic, not a measure (1.1b, ADR 0040)"


def _offer_on(offer: Offer, link: Link) -> bool:
    exporter, importer, commodity = link
    if offer.scope != commodity:
        return False
    if not offer.direction:
        raise InputError(
            f"offer seq {offer.seq} has no direction; the reachability diagnostic needs "
            "offers.csv's direction column"
        )
    return (offer.initiator, offer.responder, offer.direction) in (
        (importer, exporter, "buy"), (exporter, importer, "sell"))


def bilateral_share(
    run_offers: Sequence[Offer], link: Link, months: Sequence[str] = TEST_MONTHS
) -> float:
    reached = {o.month for o in run_offers if o.month in set(months) and _offer_on(o, link)}
    return len(reached) / len(months)


def market_states(
    access: AccessTable, link: Link, months: Sequence[str] = TEST_MONTHS
) -> dict[str, float]:
    _, importer, commodity = link
    counts: dict[str, int] = {}
    for month in months:
        state = access.state(WORLD, importer, commodity, month)
        counts[state] = counts.get(state, 0) + 1
    return {state: n / len(months) for state, n in sorted(counts.items())}


def reachability_report(
    offers: Sequence[Offer],
    links: Sequence[Link],
    access: AccessTable | None = None,
    months: Sequence[str] = TEST_MONTHS,
) -> dict[str, object]:
    bilateral = [lk for lk in links if lk[0] in COUNTRIES and lk[1] in COUNTRIES]
    market = [lk for lk in links if lk[0] == WORLD and lk[1] in COUNTRIES]
    runs: dict[tuple[str, str], dict[int, list[Offer]]] = {}
    for o in offers:
        runs.setdefault((o.condition, o.mode), {}).setdefault(o.run, []).append(o)
    conditions: dict[str, object] = {}
    for (condition, mode), by_run in sorted(runs.items()):
        conditions[f"{condition}/{mode}"] = {
            f"{e}→{i} {k}": over_runs({
                number: bilateral_share(items, (e, i, k), months)
                for number, items in sorted(by_run.items())
            })
            for e, i, k in bilateral
        }
    out: dict[str, object] = {"label": LABEL, "months": len(months), "bilateral": conditions}
    if access is None:
        out["market"] = "not computed: needs the access table"
    else:
        out["market"] = {f"{e}→{i} {k}": market_states(access, (e, i, k), months)
                         for e, i, k in market}
    return out
