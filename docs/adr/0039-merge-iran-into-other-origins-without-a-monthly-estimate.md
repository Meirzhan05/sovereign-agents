# Score China's crude from other origins as one official-data link, and as the only one without a monthly Iran estimate

**Date:** November 3, 2026; revised November 3 and November 4 after two
independent reviews.
**Status:** Accepted (owner decision, November 5, 2026), with UANI's tracker
as the only listed series. Changes:
- holdout plan Section 1.7 ("Scored links");
- 1.1(b) for China's crude in the confirmatory pool (ADR 0038);
- owner decision (b), when no listed tanker-tracking series gives monthly
  Iran→China crude for July 2023 – August 2026;
- 1.6's analog link for S7 in that case.

Details are in the plan's Section 7 (ME2, ME7, BA4).

**Owner fact, November 5, 2026:** Stetson University has no Kpler access.
The only listed series is UANI's public tracker (item 2), so the open choice
below is settled: Kpler does not count.

Owner decision (b) scores Iran→China crude against tanker-tracking estimates
(UANI, or Kpler if Stetson has access). The reason is that China's customs
data records most Iranian crude under other origins. `W→CN` crude is China's
customs total minus Russia, the US and the Iran estimate. None of these series
has been opened yet (plan Section 5).

That leaves three problems:
- **Two values.** Estimate-based scores have two values (decision b, step 4),
  so they cannot form a confirmatory number (ADR 0038).
- **Coverage.** Plan 1.7 scores a link only if a series gives its monthly flow
  for the whole test window. If no estimate does, IR→CN crude and W→CN crude
  are both unscored, China's crude shares become unavailable, and four of the
  14 clean clusters are lost: S7 and the mixed H1/T7/T8 on IR→CN crude, and H1
  and H3 on W→CN crude.
- **An open choice.** Whether Kpler counts depends on whether access is
  pursued, which would decide 14 or 12 clean clusters after the fact.

## Decision

1. **Always score one merged link, other origins → China crude.**
   - It is China's customs total minus RU→CN and US→CN crude, against the
     simulation's IR→CN plus W→CN crude, labeled "W including Iran" in every
     table.
   - It uses official data only.
   - China's three-source crude shares on it (Russia, the US, other origins)
     enter the confirmatory pool and the comparator of ADR 0038, whichever
     case below applies.
2. **Listed series, fixed at stage 1.** They are UANI's public tracker, and
   Kpler only if Stetson's access is confirmed in writing by stage 1. No series
   is added later.
3. **The case, decided by rule.** At stage 3 (plan Section 7, TM6), a script
   records each listed series' coverage, not its values. The case follows
   mechanically:
   - **Estimate case:** one listed series gives monthly IR→CN crude for every
     month from July 2023 to August 2026. That span is the test window plus
     the 24-month link scale before the pre-window of the earliest remaining
     IR→CN cluster (S7, July–September 2025).
   - **Fallback:** otherwise.
4. **The estimate case.**
   - **Separate links.** IR→CN and W→CN crude are scored separately,
     estimate-based, as decision (b) says. They carry the clusters of plan 2.8
     and every measure on those links.
   - **The merged link** enters only the three-source shares of 1.1(b) for C1,
     C2 and the comparator. It has no clusters and no other measure, so no
     volume is counted twice.
   - The four-source shares are secondary.
5. **The fallback.** The separate links are not scored, and the merged link
   takes their place in every measure.
6. **Other windows.**
   - For the in-sample comparison, the separate links are scored only in
     months the series covers; the merged link is used otherwise. This does
     not decide the case.
   - Neither separate link is seasonally adjusted unless the series covers
     five years of 2015–2024 (plan 1.0).
7. **Events under the fallback.** The merged link carries every event on
   either link, and the plan's 1.0 rule builds its clusters.
   - W→CN crude's events (H1, H3, H4) are also IR→CN crude events with the
     same direction (plan 2.7). So the merged link's clusters are those of
     IR→CN crude in plan 2.8.
   - S7 (−) and H1/T7/T8 (mixed) are clean; S8/H2, H3 and H4 are
     overlapping; the S1 cluster stays removed.
   - The merged link inherits IR→CN crude's excluded link-months.
   - The W→CN crude clusters H1 and H3 do not exist on their own. H3 on the
     merged link is overlapping, because S8 and H2 fall in its pre-window.
8. **S7's historical analogy** (plan 1.6, April 2019).
   - **Under the fallback,** `ρ_A` is computed on the same merged construction
     in 2019 (China's Comtrade total minus Russia and the US), with that
     construction's link scale.
   - **In the estimate case,** 1.6 applies if the estimate series covers
     January 2017 – June 2019. Otherwise S7 uses no change.
9. **Partial series.** A series that covers only part of the span is not used
   for scoring. It may be shown as a labeled comparison.

## Reasons

- **The confirmatory pool stays official.** The merged link keeps China's
  crude in the confirmatory pool without estimate-based data or a range.
- **No double counting.** In the estimate case the separate links carry every
  measure. The merged link is only the coarser split the confirmatory pool
  needs.
- **No choice after the fact.** Listing the series at stage 1 and reading
  coverage by script makes the case a rule, decided before its effect on the
  cluster count can be weighed.
- **Fewer clusters lost under the fallback.** There are 12 clean clusters
  against the 10 left by plan 1.7. They are not the same 12 that a W→CN-only
  merged link would give: the Hormuz pool has 6 (H1 on four links, the mixed
  merged cluster, H3 on W→CN LNG), and the other pool has 6.
- **All events kept.** Building the merged link's clusters from all its events
  follows the 1.0 rule. Keeping only W→CN events would leave the merged flow
  moving with Iran-specific shocks (T7, T8, S8, H2) that its cluster windows
  ignore.
- **The analogy.** An IR→CN response scaled by the merged link's `σ_L` would
  mix two flows: a sanction on Iran's buyers lowers IR→CN, while part of that
  volume moves into W→CN. The merged construction in 2019 has the scored
  link's definition.
- **Iran is still simulated.** It remains a country in the simulation. Only
  the scoring merges its sales to China with the market's, because official
  data do not separate them.
- **The loss is stated.** The merged link loses the Iran-specific test that
  the estimates would have given.
- **The trigger.** The span is what IR→CN's remaining clusters need for their
  link scale. A shorter series would leave S7 and the mixed cluster without a
  defined statistic.
- **Likelihood.** UANI's coverage has not been checked. If no listed series
  reaches back to July 2023, the fallback applies, so it may well be the case
  used.

## Alternatives

- **The merged link only under the fallback**, as first drafted. Rejected: the
  confirmatory pool would then be estimate-based whenever an estimate exists.
- **The merged link in every measure in the estimate case too.** Rejected: it
  would count Iran's volume twice beside the separate links.
- **Leave both links unscored**, as 1.7 says. That loses China's crude shares
  entirely and four clean clusters.
- **Carry only W→CN events on the merged link.** Rejected for the reason
  above.
- **`ρ_A` from IR→CN with the merged link's `σ_L`.** Rejected for the reason
  above. No analog for S7 under the fallback is simpler, but drops one of four
  analog clusters.
- **Use the customs data's Iranian rows.** Rejected by decision (b): they show
  little or no Iranian crude.
- **Spread the EIA SHIP Act annual total over months.** Rejected: the monthly
  shape would be invented.

## Consequences

- Every crude table shows the merged link. The separate links appear only in
  the estimate case, labeled estimate-based.
- Whether Stetson has Kpler access is recorded at stage 1. It has none
  (owner, November 5, 2026).
- Under the fallback, ME4's sensitivity set in the plan keeps six clusters (S7
  and the mixed cluster on the merged link), leaving 6.
- The comparator (ADR 0038) uses the merged link for crude, so it needs no
  Iran estimate.
