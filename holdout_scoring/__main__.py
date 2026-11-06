"""Score the holdout test from files: ``python -m holdout_scoring --help``.

Reads the documented inputs (``README.md``) and writes one JSON result:

- ``confirmatory``: re-anchored C1 and C2 (always);
- ``secondary``: their per-series, per-sub-period and per-series × sub-period
  versions (always);
- ``free_running_c2``: free-running C2, secondary, when the simulation file has
  free-running runs;
- ``forecasts``: BA3's base rate with Brier and log scores, with ``--offers``;
- ``event_pools``: the ME3, ME4 and ME8 pools, with ``--clusters``, and each
  measure's pool means with ``--cluster-values``.

Every bootstrap uses ``--seed``, which is recorded in the result with the
input files' sha256. Nothing is downloaded, so stage 3 needs no ad-hoc code.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from holdout_scoring.bootstrap import CONFIRMATORY_REPLICATES
from holdout_scoring.clusters import load_cluster_values, load_clusters, pool_report
from holdout_scoring.confirmatory import (
    FREE_RUNNING,
    build_re_anchored_sides,
    confirmatory_tests,
    free_running_c2,
    secondary_versions,
)
from holdout_scoring.forecasts import forecast_report, load_offers
from holdout_scoring.inputs import (
    derive_other_origins,
    load_comparator,
    load_reference,
    load_rules,
    load_simulation,
    sha256_file,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m holdout_scoring", description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--reference", type=Path, required=True, help="reference.csv")
    parser.add_argument("--simulation", type=Path, required=True, help="simulated_flows.csv")
    parser.add_argument("--rules", type=Path, required=True, help="scoring_rules.json")
    parser.add_argument("--comparator", type=Path, required=True,
                        help="the frozen BA1 record (…-primary-comparator.json)")
    parser.add_argument("--seed", type=int, required=True, help="recorded in the result")
    parser.add_argument("--replicates", type=int, default=CONFIRMATORY_REPLICATES)
    parser.add_argument("--offers", type=Path, help="offers.csv: adds BA3 forecast scores")
    parser.add_argument("--clusters", type=Path, help="clusters.csv: adds the event pools")
    parser.add_argument("--cluster-values", type=Path,
                        help="cluster_values.csv: adds each measure's pool means (needs --clusters)")
    parser.add_argument("--out", type=Path, required=True, help="result JSON to write")
    args = parser.parse_args(argv)
    if args.cluster_values and not args.clusters:
        parser.error("--cluster-values needs --clusters")

    reference = derive_other_origins(load_reference(args.reference))
    simulation = load_simulation(args.simulation)
    rules = load_rules(args.rules)
    comparator = load_comparator(args.comparator)
    sides = build_re_anchored_sides(reference, simulation, rules, comparator)
    report = confirmatory_tests(reference, simulation, rules, comparator, seed=args.seed,
                                replicates=args.replicates, prepared=sides)
    secondary = secondary_versions(reference, simulation, rules, comparator, seed=args.seed,
                                   replicates=args.replicates, prepared=sides)
    free_running: object = "not computed: no free-running runs in the simulation file"
    if simulation.has_mode(FREE_RUNNING):
        free_running = [s.to_dict() for s in free_running_c2(
            reference, simulation, rules, seed=args.seed, replicates=args.replicates)]
    payload: dict[str, object] = {
        "confirmatory": report.to_dict(),
        "secondary": [s.to_dict() for s in secondary],
        "free_running_c2": free_running,
        "adr0039_case": rules.adr0039_case,
        "comparator": dict(comparator.choice),
        "comparator_record": dict(comparator.metadata),
    }
    if args.offers:
        payload["forecasts"] = forecast_report(load_offers(args.offers))
        payload["offers_sha256"] = sha256_file(args.offers)
    if args.clusters:
        clusters = load_clusters(args.clusters)
        values = load_cluster_values(args.cluster_values, clusters) if args.cluster_values else None
        payload["event_pools"] = pool_report(clusters, rules, values)
        payload["clusters_sha256"] = sha256_file(args.clusters)
        if args.cluster_values:
            payload["cluster_values_sha256"] = sha256_file(args.cluster_values)
    args.out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
