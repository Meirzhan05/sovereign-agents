"""The 1.6 random baseline's choices (plan 1.6, re-freeze 1; owner choice RF9).

The random baseline plays the real-data engine with 100 seeds; the engine
calls these functions where a model would answer. Running it needs that
engine, which is not built: this module only fixes the draws, so they are
frozen with the measures. Its runs are scored with the same measures as the
model runs.

- **Commodity slot** (non-skipped): a uniformly random choice among the slot's
  legal menu cells (partner × direction × size × price) and HOLD. HOLD ends
  the country's phase, as for a model (ADR 0040).
- **Forecasts**: uniform on [0, 1] per F2 entry (ADR 0041).
- **Market step**: each series' order is drawn uniformly from the legal
  orders, buys and sells as signed multiples of the series' smallest size
  step, zero included, each equally likely (ADR 0042; RF9).
- There is no investment action (ADR 0043).
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np

from holdout_scoring.slots import HOLD

RANDOM_SEEDS = 100


def policy_rng(seed: int, stream: int = 0) -> np.random.Generator:
    """One generator per baseline seed; ``stream`` separates slot, forecast and market draws."""
    return np.random.default_rng(np.random.SeedSequence([seed, stream]))


def choose(menu_cells: Sequence[str], rng: np.random.Generator) -> str:
    """A uniformly random legal cell or HOLD; HOLD is always legal."""
    options = [c for c in menu_cells if c != HOLD] + [HOLD]
    if len(set(options)) != len(options):
        raise ValueError("menu cells must be distinct")
    return options[int(rng.integers(0, len(options)))]


def forecasts(entries: Sequence[str], rng: np.random.Generator) -> dict[str, float]:
    """Uniform on [0, 1] per F2 entry."""
    values = rng.uniform(0.0, 1.0, size=len(entries))
    return {e: float(v) for e, v in zip(entries, values, strict=True)}


def legal_orders(step: float, max_buy: float, max_sell: float) -> list[float]:
    """Every legal order: ``k × step`` from ``−⌊max_sell/step⌋`` to ``⌊max_buy/step⌋``.

    Positive buys, negative sells, zero included. ``max_buy`` and ``max_sell``
    are the engine's legal limits for the series this round (need, storage,
    stock, access limits and affordability), in plan units.
    """
    if step <= 0 or max_buy < 0 or max_sell < 0:
        raise ValueError("step must be positive and the limits not negative")
    eps = 1e-9
    buys = math.floor(max_buy / step + eps)
    sells = math.floor(max_sell / step + eps)
    return [k * step for k in range(-sells, buys + 1)]


def market_order(step: float, max_buy: float, max_sell: float, rng: np.random.Generator) -> float:
    """RF9: each legal order equally likely."""
    orders = legal_orders(step, max_buy, max_sell)
    return orders[int(rng.integers(0, len(orders)))]
