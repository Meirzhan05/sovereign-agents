# Two confirmatory comparisons on official data, a comparator chosen on the development window, and their bootstrap

**Date:** November 3, 2026; revised November 3 and November 4 after two
independent reviews.
**Status:** Accepted (owner decision, November 5, 2026). Item 2's crude
shares use the merged other-origins link of ADR 0039, accepted the same day.
Changes how holdout plan
Section 1.6's "beats a baseline" rule and its bootstrap apply to two
comparisons, and which sources China's crude shares use in them (1.1b). Details
are in the plan's Section 7 (TM4, ME1, ME2, BA1, SS1, SS3).

The holdout plan defines about twenty measures, four conditions and six
baselines. It says the simulation beats a baseline on a measure "only if the
interval excludes zero", with a 95% block-bootstrap interval for each
comparison. Applied to every pair, that is dozens of tests at 5% each, and
some would pass by chance. The plan does not say which baseline a claim must
beat, or how many months a claim needs.

After the known events are excluded, the sample is thin (plan 7.2):
- four of China's five share series keep only 10 or 11 of the 20 test months;
- from March to November 2025, the only remaining series is pipeline gas;
- the event measures rest on 14 clusters from seven event groups.

Under owner decision (b), China's crude shares are estimate-based, may not be
pooled with official-data scores without that label, and carry two values.

## Decision

1. **Confirmatory comparisons: two, on the retrospective test window, frozen
   at stage 1.** There are no prospective months (ADR 0037, rejected November
   5, 2026). Both
   comparisons use China's import-share error (1.1b), pooled as in item 2, in
   re-anchored mode, with intervals by the bootstrap of item 5:
   - **C1:** country adapters against the primary comparator (item 3).
   - **C2:** country adapters against the neutral adapter.

   **Holm's procedure** over the two decides:
   - If neither comparison's 97.5% interval excludes zero, there is no
     confirmatory claim.
   - If one's does, that comparison is a claim, and the other is a claim if
     its 95% interval excludes zero.

   **Frozen at stage 1.** Both comparisons keep their stage-1 definitions
   whatever a later re-freeze under plan 1.0 does. That covers 1.1(b), the
   pool, the comparator, the minimum, the sign condition, the bootstrap, the
   test months, the scored links and the known-event rule.
   - If a re-freeze revises any of these, both versions are computed. The
     stage-1 version stays confirmatory, and the revised one is secondary.
   - If the stage-1 version can no longer be computed, C1 and C2 are reported
     as not computed, and nothing replaces them.
2. **The pool: official data only.**
   - The pooled value is the mean share error over all of China's remaining
     commodity-months, each counted once. It is a ratio, so a month weighs by
     its number of remaining series, from 1 to 5.
   - China's crude shares in it use the three-source split of ADR 0039:
     Russia, the US and other origins. That split comes from official data in
     every case.
   - The four-source, estimate-based crude shares of decision (b) are a
     secondary result, with their range.
3. **Primary comparator.** For each of China's five series:
   - **Candidates** are the 1.6 baselines that apply to it: no change and
     trend for crude, LNG and pipeline gas; no change, trend and seasonal for
     soybeans and wheat.
   - **Selection.** The comparator is the candidate with the lowest one-step
     mean absolute share error over January 2019 – April 2022, the development
     window.
   - **Data.** It is computed from a Comtrade download of China's monthly
     imports by origin for October 2017 – April 2022, saved with sha256
     sidecars. It is frozen at stage 1, before any holdout data are
     downloaded, and stage 1 is not complete until it is done.
   - **Test months.** The comparator's test-month values come from the scoring
     vintage.
   - **Ties** go to no change. There is no other fallback.
4. **Minimum months and the sign condition.**
   - A confirmatory comparison needs at least 12 months with a value.
   - C1 and C2 are also computed without pipeline gas, on 11 months. That
     version is descriptive and reported with its interval.
   - Any confirmatory result, favorable or unfavorable, needs both: the
     full-pool result of item 1, and the same sign without pipeline gas.
     Otherwise the report says the result rests on pipeline gas and makes no
     confirmatory claim.
   - Comparisons on fewer than 12 months (one commodity, one sub-period)
     are descriptive.
5. **Bootstrap for C1 and C2.**
   - **Blocks.** Circular blocks over the 20 test months. Each replicate draws
     seven blocks of three consecutive months, each starting at a month chosen
     uniformly and wrapping from August 2026 to January 2025, and keeps the
     first 20 months.
   - **Same months on both sides.** The month draw is shared by both sides of
     a comparison.
   - **Runs.** Independently, five runs are drawn with replacement from each
     simulated condition's five runs. The comparator in C1 is not resampled.
   - **Empty replicates.** A replicate with no commodity-month in the version
     without pipeline gas (about 0.06% of replicates; 0.4% with combined
     January–February data) is drawn again, and the count is reported.
   - **Replicates and levels.** 10,000 replicates, with the 97.5% and 95%
     intervals that item 1 needs.
   - **1.4(b) for C2.** A difference smaller than the larger of the two
     conditions' between-run standard deviations of the pooled measure is
     reported as "not distinguishing", whatever the interval (plan 1.4b).
   - **Scope.** The same procedure, at 95%, serves every secondary version of
     C1 and C2: without pipeline gas, per commodity, per sub-period,
     and free-running C2. Other comparisons keep 1.6's months-only
     procedure with 2,000 resamples, on the same circular blocks.
6. **Report order.**
   1. The main result, as plan 1.6 fixes it: realism (1.1) in free-running
      mode, descriptive.
   2. C1 and C2.
   3. **Primary descriptive measures**, not tested:
      - event reaction 1.1(e) on the clean clusters: by cluster, by event
        group, in the plan's single primary pool, and in a Hormuz and an other
        pool;
      - forecast accuracy 1.3(a) and selection gap 1.3(c), per country and
        pooled, for every condition.
   4. Everything else.
7. **Everything else in plan Section 1 is secondary.** It is reported with its
   95% interval where the plan gives one and described as not confirmatory.
   Findings not named in Section 1 stay exploratory.

No other measure's definition changes.

## Reasons

- **C1 and C2.** C1 is the plan's main realism measure (1.1b, decision c), in
  the mode the plan already uses for baselines. C2 is the comparison ADR 0031
  names as the country effect, and the reason the project fine-tunes per
  country. C2 uses the same mode so that both tests use one set of runs.
- **Holm over two** keeps the chance of any false confirmatory claim, in
  either direction, at or below 5%, as Bonferroni does.
  - It makes every claim Bonferroni makes.
  - It differs only when one comparison passes at 97.5% and the other at 95%
    but not 97.5%. Holm then claims both.
  - A false "beats" alone has a chance of about 2.5%.
- **Frozen at stage 1.** Re-freezes come after the test design, and the
  researcher already knows some 2025–2026 outcomes (plan Section 7). A rule
  that revisions use none of them cannot be checked by anyone else, so the
  tests do not depend on it.
- **Official data only.** A confirmatory number needs one value, and decision
  (b) forbids mixing estimate-based and official scores without a label. The
  three-source split keeps crude in the pool.
- **The sign condition.**
  - The 12-month minimum is met only because of pipeline gas, whose split is
    set largely by long-term contracts. The contested sample is 11 months.
  - The condition stops a pipeline-gas result, favorable or not, being read
    as a result on contested trade, and it adds no test.
- **The comparator** makes the claim "beats the best simple forecast chosen in
  advance".
  - The development window keeps the choice out of the in-sample comparison
    (November 2022 – June 2024), where it would score optimistically.
  - It also obeys the rule that nothing is chosen by a score from May 2022 on.
  - Computing it at stage 1, from data that predate the holdout, leaves no
    optional step to take with the test data in hand.
- **The bootstrap.**
  - Resampling runs puts between-run variation into the interval; 1.6's
    months-only bootstrap leaves it out.
  - Circular blocks give every month the same chance of being drawn.
  - A shared month draw compares both sides on the same months.
  - 10,000 replicates leave about 125 values in each tail of a 97.5%
    interval, against about 25 with 2,000.
  - 1.4(b) is fixed text and must hold for C2.
- **Report order.** 1.6 makes free-running the main result. The confirmatory
  tests are re-anchored because they compare with a baseline, so they follow
  it.
- **Twelve months** is one seasonal cycle and four blocks of three.
- **The event measures cannot carry a test.** Suppose, as an illustration,
  that each cluster agreed in direction by chance half the time. Then 11 of 14
  would give a one-sided p of 0.029. But the clusters come from seven event
  groups, and 6 of 7 gives 0.063.

## Alternatives

- **Every comparison equal, as written.** Rejected: many simultaneous tests
  with no correction.
- **C1 only.** Rejected: the case for country adapters would go untested.
- **Bonferroni over two**, as first drafted. Simpler to state, and never makes
  more claims than Holm.
- **Let re-freezes revise C1 and C2.** Rejected: the revision could be shaped
  by known outcomes.
- **Make C1 and C2 secondary whenever a re-freeze touches them.** Stricter;
  rejected as the recommendation because a forced revision would leave no test
  even when the stage-1 version can be computed.
- **Crude out of the pool, or estimate-based crude in it.** Rejected: one
  drops the main oil series, the other gives the test two values.
- **A minimum of 12 months per series.** Rejected: only pipeline gas reaches
  it, so there would be no confirmatory test.
- **Confirmatory only if the pool without pipeline gas has 12 months.** The
  strict option, which the owner may prefer. With 11 months there would be no
  confirmatory test.
- **Comparator chosen on January 2022 – December 2024.** Rejected: it
  overlaps the in-sample comparison and breaks the development-window rule.
- **Comparator computed at stage 2, with no change as the fallback.**
  Rejected: the step could be skipped once it was plain which comparator was
  easier to beat.
- **No change as the comparator everywhere, fixed now.** Simplest. It is a
  weaker bar where trend or seasonal forecasts do better.
- **Beat every baseline.** Rejected: more tests with no correction.
- **The historical analogy as primary.** Rejected: among the clean clusters it
  differs from no change for four clusters, and nowhere outside post-windows.
- **1.6's bootstrap unchanged for C1 and C2.** Rejected: it understates the
  uncertainty of a difference between conditions, and its tails are thin at
  97.5%.
- **Moving (non-circular) blocks.** Rejected: the first and last months would
  be drawn less often.
- **Leading the report with C1 and C2.** Rejected: it changes 1.6's main
  result.

## Consequences

- The report opens with the free-running main result, then C1 and C2, then
  the primary descriptive measures, then the rest, each labeled.
- Stage 1 includes a Comtrade download of China's monthly by-origin data for
  October 2017 – April 2022 (the seasonal inputs reach 15 months back) and the
  comparator computation. It needs no Iran estimate, because crude uses the
  merged official link.
- The 95% interval, the block length and the 2,000 resamples of 1.6 stay for
  every comparison other than C1, C2 and their versions.
- If China reports January and February combined, the full pool has 16 months
  and the pool without pipeline gas has 7 (plan 7.3, TM2).
