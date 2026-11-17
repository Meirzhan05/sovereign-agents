"""Score the holdout runs on the measures that need no real 2025-2026 trade data.

    uv run python -m holdout_scoring.model_only --tables DIR --out result.json

For the rough draft (owner, November 17, 2026): the stage 3 download of real trade data
comes after the draft, so the confirmatory tests (C1, C2) and every measure that compares
with real flows wait for it. These sections read only the exporter's tables, the same
functions the full command calls: BA3's forecast scores against the base rate, 1.3(c)'s
slot gap, 1.4(b)'s first-round agreement, 1.0's diagnostics and 1.3(d)'s shared mistakes.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from holdout_scoring import slot_agreement
from holdout_scoring.diagnostics import diagnostics_report, load_refusals, load_round_end
from holdout_scoring.forecasts import forecast_report, load_offers
from holdout_scoring.inputs import load_simulation, sha256_file
from holdout_scoring.shared_mistakes import shared_report
from holdout_scoring.slots import gap_report, load_menus, load_slots

TABLES = ("simulated_flows", "offers", "slots", "menus", "round_end", "refusals")


def model_only_report(tables: Path) -> dict[str, object]:
    path = {name: tables / f"{name}.csv" for name in TABLES}
    offers = load_offers(path["offers"])
    slots, menus = load_slots(path["slots"]), load_menus(path["menus"])
    return {
        "not_computed": "C1, C2 and every measure against real flows: they need the stage 3 "
                        "download, which comes after the draft",
        "forecasts": forecast_report(offers),
        "slot_gap": gap_report(slots, menus),
        "first_round_agreement": slot_agreement.agreement_report(slots),
        "diagnostics": diagnostics_report(slots, load_simulation(path["simulated_flows"]),
                                          load_round_end(path["round_end"]),
                                          load_refusals(path["refusals"])),
        "shared_mistakes": shared_report(offers, slots, menus),
        **{f"{name}_sha256": sha256_file(p) for name, p in path.items()},
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tables", type=Path, required=True, help="the exporter's directory")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    report = model_only_report(args.tables)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
