"""Mean over runs with the range, the way plan 1.0 reports every measure."""

from __future__ import annotations

import math
from collections.abc import Mapping


def over_runs(per_run: Mapping[int, float | None], reason: str = "") -> dict[str, object]:
    """Per-run values with their mean, minimum and maximum (plan 1.0: per-run values kept).

    A run whose value is ``None`` (not computable) leaves the mean, minimum and
    maximum empty, with ``reason`` and the runs named: no run is dropped
    silently.
    """
    runs = {str(r): v for r, v in sorted(per_run.items())}
    missing = [str(r) for r, v in sorted(per_run.items()) if v is None]
    if not per_run or missing:
        return {"runs": runs, "mean": None, "min": None, "max": None,
                "reason": f"not computed in run(s) {', '.join(missing) or 'none'}"
                          + (f": {reason}" if reason else "")}
    values = [float(v) for v in per_run.values() if v is not None]
    return {"runs": runs, "mean": math.fsum(values) / len(values), "min": min(values),
            "max": max(values), "reason": None}
