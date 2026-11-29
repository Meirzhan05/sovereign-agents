"""Score the holdout test from files: ``python -m holdout_scoring --help``.

Reads the documented inputs (``README.md``) and writes one JSON result:

- ``confirmatory``: re-anchored C1 and C2 (always);
- ``secondary``: their per-series, per-sub-period and per-series × sub-period
  versions (always);
- ``free_running_c2``: free-running C2, secondary, when the simulation file has
  free-running runs;
- ``forecasts``: BA3's base rate with Brier and log scores, with ``--offers``;
- ``two_month_comparison``: each combined January–February value in the test
  window against the simulation's two-month total, labeled secondary (TM2
  check 3; always, empty when nothing is combined);
- ``estimate_based_crude``: ME2's four-source crude shares with decision (b)'s
  two values, secondary, in ADR 0039's estimate case only (needs
  ``--ship-act-2025-total``); under the fallback it says why it is unavailable;
- ``event_pools``: the ME3, ME4 and ME8 pools, with ``--clusters``, and each
  measure's pool means with ``--cluster-values``; clusters that TM2's window
  rule leaves with fewer than two post-window months are unavailable;
- ``links``: 1.1(a) direction, (c) level and (d) change, primary and on all
  link-months, with re-exports, resolution and RF4's flag, with
  ``--measure-inputs`` (the flag also needs ``--access`` and ``--sell-amounts``);
- ``reachability``: 1.1(b)'s reachability diagnostic, with ``--offers``;
- ``event_responses``: 1.1(e) and (f) per cluster and pooled, with ``--clusters``;
- ``sanctions``: 1.1(g), with ``--sanctions``;
- ``forecast_accuracy``: 1.3(a) with its breakdowns and month-block interval,
  with ``--offers``;
- ``market_forecasts``: 1.3(b), "not applicable in this rules version" (always);
- ``slot_gap``, ``first_round_agreement``, ``diagnostics``: 1.3(c), 1.4(b)
  and 1.0's diagnostics, with ``--slots`` and ``--menus`` (diagnostics also
  read ``--round-end`` and ``--refusals``);
- ``shared_mistakes``: 1.3(d), with ``--offers``, ``--slots`` and ``--menus``;
- ``plan_agreement``: 1.4(a), with ``--statements`` and ``--actions``;
- ``swap_panel``: 1.2(a), with ``--swap-samples`` and ``--swap-forecasts``
  (``--swap-market`` adds the market diagnostic).

Every bootstrap uses ``--seed``, which is recorded in the result with the
input files' sha256. Nothing is downloaded, so stage 3 needs no ad-hoc code.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from holdout_scoring import plan_parser, slot_agreement, swap_panel
from holdout_scoring.bootstrap import CONFIRMATORY_REPLICATES
from holdout_scoring.clusters import load_cluster_values, load_clusters, pool_report
from holdout_scoring.confirmatory import (
    FREE_RUNNING,
    build_re_anchored_sides,
    confirmatory_tests,
    free_running_c2,
    secondary_versions,
)
from holdout_scoring.diagnostics import diagnostics_report, load_refusals, load_round_end
from holdout_scoring.estimate_crude import estimate_based_crude
from holdout_scoring.forecast_accuracy import accuracy_report
from holdout_scoring.forecasts import forecast_report, load_offers
from holdout_scoring.inputs import (
    ESTIMATE,
    derive_other_origins,
    load_comparator,
    load_reference,
    load_rules,
    load_simulation,
    sha256_file,
)
from holdout_scoring.jan_feb import cluster_windows, tm2_unavailable_clusters, two_month_comparison
from holdout_scoring.links import link_report
from holdout_scoring.measure_inputs import (
    load_access,
    load_measure_inputs,
    load_sell_amounts,
    scored_links,
)
from holdout_scoring.reachability import reachability_report
from holdout_scoring.responses import event_report
from holdout_scoring.sanctions import load_sanctions, sanction_report
from holdout_scoring.shared_mistakes import shared_report
from holdout_scoring.slots import gap_report, load_menus, load_slots

MARKET_FORECASTS = (
    "not applicable in this rules version: prices are W(t−1), known when a country acts "
    "(ADR 0041, Decision 2), and need is an input (plan 1.3b, re-freeze 1)"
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
                        help="the frozen BA1 record (data/comparison-forecast.json)")
    parser.add_argument("--seed", type=int, required=True, help="recorded in the result")
    parser.add_argument("--replicates", type=int, default=CONFIRMATORY_REPLICATES)
    parser.add_argument("--offers", type=Path, help="offers.csv: adds BA3 forecast scores")
    parser.add_argument("--clusters", type=Path, help="clusters.csv: adds the event pools")
    parser.add_argument("--cluster-values", type=Path,
                        help="cluster_values.csv: adds each measure's pool means (needs --clusters)")
    parser.add_argument("--ship-act-2025-total", type=float,
                        help="ADR 0039 estimate case: the EIA SHIP Act figure as the IR→CN "
                             "crude total over 2025, in reference units (decision b step 4)")
    parser.add_argument("--measure-inputs", type=Path,
                        help="measure_inputs.json: adds 1.1(a), (c) and (d)")
    parser.add_argument("--access", type=Path, help="access.csv (ADR 0042's access table)")
    parser.add_argument("--sell-amounts", type=Path, help="sell_amounts.csv (ADR 0043's input)")
    parser.add_argument("--sanctions", type=Path, help="sanctions.csv: adds 1.1(g)")
    parser.add_argument("--slots", type=Path, help="slots.csv (ADR 0040's commodity slots)")
    parser.add_argument("--menus", type=Path, help="menus.csv (each slot's legal cells)")
    parser.add_argument("--round-end", type=Path, help="round_end.csv: 1.0's diagnostics")
    parser.add_argument("--refusals", type=Path, help="refusals.csv: affordability refusals")
    parser.add_argument("--statements", type=Path, help="statements.csv: 1.4(a)'s texts")
    parser.add_argument("--actions", type=Path, help="actions.csv: 1.4(a)'s own actions")
    parser.add_argument("--swap-samples", type=Path, help="swap_samples.csv: 1.2(a)")
    parser.add_argument("--swap-forecasts", type=Path, help="swap_forecasts.csv: 1.2(a)")
    parser.add_argument("--swap-market", type=Path, help="swap_market.csv: 1.2(a)'s diagnostic")
    parser.add_argument("--out", type=Path, required=True, help="result JSON to write")
    args = parser.parse_args(argv)
    if args.cluster_values and not args.clusters:
        parser.error("--cluster-values needs --clusters")
    for needs, given, names in (
        ((args.slots, args.menus), any((args.slots, args.menus)), "--slots and --menus"),
        ((args.statements, args.actions), any((args.statements, args.actions)),
         "--statements and --actions"),
        ((args.swap_samples, args.swap_forecasts), any((args.swap_samples, args.swap_forecasts,
                                                        args.swap_market)),
         "--swap-samples and --swap-forecasts"),
    ):
        if given and not all(needs):
            parser.error(f"these go together: {names}")
    if (args.round_end or args.refusals) and not args.slots:
        parser.error("--round-end and --refusals need --slots")

    reference = derive_other_origins(load_reference(args.reference))
    simulation = load_simulation(args.simulation)
    rules = load_rules(args.rules)
    comparator = load_comparator(args.comparator)
    if rules.adr0039_case == ESTIMATE and args.ship_act_2025_total is None:
        parser.error("the ADR 0039 estimate case needs --ship-act-2025-total (decision b step 4)")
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
        "two_month_comparison": two_month_comparison(reference, simulation, rules),
        "estimate_based_crude": estimate_based_crude(
            reference, simulation, rules, comparator, ship_act_2025_total=args.ship_act_2025_total,
            seed=args.seed, replicates=args.replicates),
    }
    links = scored_links(rules.adr0039_case)
    access = load_access(args.access) if args.access else None
    sell = load_sell_amounts(args.sell_amounts) if args.sell_amounts else None
    for name, path in (("access", args.access), ("sell_amounts", args.sell_amounts),
                       ("measure_inputs", args.measure_inputs), ("sanctions", args.sanctions)):
        if path:
            payload[f"{name}_sha256"] = sha256_file(path)
    if args.measure_inputs:
        payload["links"] = link_report(reference, simulation, rules, links,
                                       load_measure_inputs(args.measure_inputs), access, sell)
    if args.sanctions:
        payload["sanctions"] = sanction_report(load_sanctions(args.sanctions), reference,
                                               simulation, rules)
    if args.offers:
        offers = load_offers(args.offers)
        payload["forecasts"] = forecast_report(offers)
        payload["reachability"] = reachability_report(offers, links, access)
        payload["forecast_accuracy"] = accuracy_report(offers, rules, seed=args.seed)
        payload["offers_sha256"] = sha256_file(args.offers)
    payload["market_forecasts"] = MARKET_FORECASTS
    if args.slots:
        slots, menus = load_slots(args.slots), load_menus(args.menus)
        payload["slot_gap"] = gap_report(slots, menus)
        payload["first_round_agreement"] = slot_agreement.agreement_report(slots)
        payload["diagnostics"] = diagnostics_report(
            slots, simulation,
            load_round_end(args.round_end) if args.round_end else (),
            load_refusals(args.refusals) if args.refusals else ())
        if args.offers:
            payload["shared_mistakes"] = shared_report(offers, slots, menus)
    if args.statements:
        payload["plan_agreement"] = plan_parser.agreement_report(
            plan_parser.load_texts(args.statements), plan_parser.load_actions(args.actions))
    if args.swap_samples:
        payload["swap_panel"] = swap_panel.panel_report(
            swap_panel.load_samples(args.swap_samples),
            swap_panel.load_forecasts(args.swap_forecasts),
            swap_panel.load_market(args.swap_market) if args.swap_market else None)
    for name, path in (("slots", args.slots), ("menus", args.menus),
                       ("round_end", args.round_end), ("refusals", args.refusals),
                       ("statements", args.statements), ("actions", args.actions),
                       ("swap_samples", args.swap_samples),
                       ("swap_forecasts", args.swap_forecasts),
                       ("swap_market", args.swap_market)):
        if path:
            payload[f"{name}_sha256"] = sha256_file(path)
    if args.clusters:
        clusters = load_clusters(args.clusters)
        values = load_cluster_values(args.cluster_values, clusters) if args.cluster_values else None
        pools = pool_report(clusters, rules, values,
                            tm2_unavailable=tm2_unavailable_clusters(clusters, reference))
        pools["tm2_windows"] = {cid: {"pre": w.pre.to_dict(), "post": w.post.to_dict()}
                                for cid, w in cluster_windows(clusters, reference).items()}
        payload["event_pools"] = pools
        payload["event_responses"] = event_report(
            clusters, reference, simulation, rules,
            tm2_unavailable=tm2_unavailable_clusters(clusters, reference))
        payload["clusters_sha256"] = sha256_file(args.clusters)
        if args.cluster_values:
            payload["cluster_values_sha256"] = sha256_file(args.cluster_values)
    args.out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
