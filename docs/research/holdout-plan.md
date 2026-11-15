# Milestone 3 holdout plan

**Date:** October 26, 2026. **Status:** Draft for the owner's review. Nothing in
this plan has been run against a model. The owner decided three design
questions on October 26, 2026 ([Section 6](#6-owner-decisions-of-october-26-2026)):
keep Olmo 3 7B Instruct and exclude events it already knows, score Iran→China
crude against tanker-tracking estimates, and lag each country's import need by
one month.

This plan fixes, before any holdout run, what will be measured, which real
events the simulation is tested on, how training-data leakage is checked, and
which months are scored. It follows ADR 0030 (per-country fine-tuning) and ADR
0031 (Olmo 3 7B Instruct, four commodities, one round per month, holdout from
January 2025). The research question is still open; any finding from this plan
that was not named here in advance is labeled exploratory.

Every fact about an event, a dataset or a tool is cited to a page that was
opened while writing this plan. Facts that were looked for and not confirmed
are listed in [Section 5](#5-what-could-not-be-verified) and are not used.

## Summary

- **Test months:** January 2025 to August 2026 (20 rounds). August 2026 is the
  last month for which China's final customs bulletin covers all five commodity
  series; the holdout run ends there. **Warm-up:** July to
  December 2024 (6 rounds, unscored). **Pre-cutoff comparison:** November 2022
  to June 2024 (20 rounds), a separate run with its own warm-up, scored with the
  month-level measures only and labeled in-sample. **No prospective window**
  (owner decision, November 5, 2026: one semester leaves no time to wait for
  new months; ADR 0037 rejected).
- **Events:** 38 dated events, each confirmed on an official page: US–China
  tariffs and the Busan and Beijing deals, US sanctions on Chinese refineries
  that buy Iranian oil, the Rosneft and Lukoil designations, EU and UK Russia
  packages and price-cap changes, the EU Russian gas ban, the UN snapback, OPEC+
  decisions, and the 2026 Strait of Hormuz closure. 30 of them have a scored
  link and an expected direction (Section 2.7); they form 32 link clusters
  (Section 2.8). The other 8 are context only.
- **Leakage:** infini-gram has no index of Olmo 3's pretraining data, and the
  Hugging Face viewer search is turned off for it. The data can be downloaded
  instead: every Common Crawl document carries its URL and crawl date. A pilot
  of 481,854 documents from five Common Crawl folders found none crawled after
  December 2024 and no hits for any distinctive 2025–2026 event phrase. That is
  a 0.01% sample. On the Stetson server, the date audit of the 29,484 Common
  Crawl shards outside the six topic folders (2.81 billion documents) found
  none crawled after December 2024 (Section 3.3). The phrase scan of the
  other 36,234 shards (1.22 billion documents) found none either and no
  document describing a holdout event, so the pretraining mix is clear.
  Probes on all 38 events found none known beyond the post-training leak
  (Section 3.6). **The midtraining mix contains 2025 web pages:** its
  STEM-Heavy Crawl (4.9 million documents) was crawled March to June 2025. A
  rule-based search of it found T1, T2, T4, T5, O1 and S1 described as having
  happened (Section 3.3, step 3). **Olmo 3's
  post-training data was scanned and does contain 2025 facts:** its tool-use SFT
  subset includes 2025 web-search results on the US–China tariffs (Section
  3.4). The owner keeps the Instruct model; every test event is probed once
  the server is reachable, and any event the model already knows is excluded
  from scoring (Section 6, decision a).
- **Remaining test design (accepted, November 5, 2026):** Section 7 lists
  what is fixed and what was open. It sets:
  - development months;
  - two confirmatory comparisons on official data, with their bootstrap;
  - a primary comparator and minimum sample sizes.

  It was revised on November 3 and 4 after two independent reviews. On
  November 5 the owner dropped its prospective part (ADR 0037 rejected),
  accepted ADR 0038 (the two confirmatory comparisons), ADR 0039 (one merged
  official-data crude link for other origins) and ADR 0040 (more than one
  action per round), stated that Stetson has no Kpler access, and accepted
  every other Section 7 recommendation as written. **Stage 1 (TM6) is
  complete (November 5, 2026):** the comparator was computed from a hashed
  Comtrade download of October 2017 – April 2022 and frozen. It is no change
  for all five series (BA1).
- **Preconditions:** the realism measures assume engine rules that were
  adopted on November 5 and 7, 2026 (ADRs 0040–0045) but are not built yet
  (Section 1.0, "Preconditions"). The measures they touch are revised and
  frozen again before any holdout run.

## 1. Measures, fixed in advance

All measures are computed by the researcher from recorded traces and the
reference datasets after a run. No measure is shown to a country model. A
measure that cannot be computed for a month (missing real data, no eligible
offers) is reported as unavailable, never as zero.

**Re-freeze 1 (accepted by the owner, November 9, 2026).** ADRs 0040–0045
changed rules these measures depend on, so 1.0 "Preconditions" requires them
to be revised and frozen again before any holdout run. Each change is marked
*Revised (re-freeze 1, November 9, 2026; ADR …)* or *Added (…)*
where it is made. The record lists every measure touched, the reason, and ten
owner choices the ADRs left open (RF1–RF10), all accepted as recommended:
`docs/research/holdout-refreeze-1.md`. **The stage-1 definitions of C1 and C2 do not change** (TM4,
ADR 0038): 1.1(b) as written, the pool, the comparator, the 12-month minimum,
the sign condition, the bootstrap, Holm's procedure, the test months, the
scored links and the known-event rule are all as frozen at stage 1.

### 1.0 Common definitions

- **Countries** `c ∈ {CN, US, RU, IR}`. **Commodities** `k ∈ {crude, gas_pipe,
  gas_lng, soy, wheat}`. Pipeline gas and LNG are separate series and are also
  reported summed as `gas`.
- **Month** `t`: one simulated round equals one calendar month (ADR 0031).
- **Flow** `F(i→j, k, t)`: physical quantity shipped from exporter `i` to
  importer `j`. Units: crude in thousand barrels per day (kb/d, monthly
  average), gas in billion cubic metres (bcm), soybeans and wheat in thousand
  tonnes (kt). The passive world market is a fifth node `W`.
  *Revised (re-freeze 1, November 9, 2026; ADR 0041).* The engine
  trades in these units (ADR 0041, Decision 1), so `S` needs no conversion.
  Stocks are volumes: crude is stored in thousand barrels (kb), so `x` kb/d
  traded in a month of `n` days moves `x × n` kb, and a month's crude flow in
  kb/d is the kb moved that month divided by its days. Payments are in million
  US dollars. China's customs data reports crude and gas in tonnes. Every
  series reported in another unit is converted with **the factors fixed at
  stage 2 (conversion-factors record)**: barrels per tonne for crude, cubic
  metres per tonne for gas, and the bcm-to-mmbtu factor that gas payments use
  (ADR 0041). The same factors convert the reference series `R`, the input
  series (need and sell amount, below) and the baselines' inputs, so reality,
  inputs and simulation share one unit. This plan gives no values; the record
  does, and they are fixed before any holdout run (TM6).
- **Need** `N(j, k, t)`: country `j`'s need for commodity `k` in round `t` is
  its real total import need of month `t−1` (owner decision (c), Section 6).
  Observations show real prices and statistics only up to month `t−1`.
  *Revised wording (re-freeze 1, November 9, 2026; ADRs 0041, 0043);
  the definition is unchanged.* Where no official monthly import total exists,
  the need is ADR 0043's estimate (EIA *Short-Term Energy Outlook* or
  International Energy Statistics for oil and gas; the WASDE/PSD
  marketing-year value spread by the 2015–2021 mirror-data seasonal profile
  for grains), from the edition published in month `t−1` or earlier, and
  labeled an estimate. Official monthly totals come from one **input
  vintage** downloaded before the runs, totals only and never by origin
  (ADR 0043, Decision 4; TM6). It is separate from the stage-3 scoring vintage
  (TM2), which alone gives `R`. The price a country sees in round `t` is the
  last published month, `W(t−1)` (ADR 0041, Decision 2).
- **Sell amount** `X(i, k, t)`. *Added (re-freeze 1, November 9, 2026;
  ADR 0043).* Country `i`'s real total exports of series `k` in
  month `t−1`, added at round start to a sell-only stock that cannot be
  consumed against `i`'s own need (separate streams, ADR 0043 Decision 2, S2).
  Where no official monthly export total exists (Russia since December 2021,
  Iran since 2010, and any other such cell), it is production minus domestic
  use from the EIA *Short-Term Energy Outlook* (or International Energy
  Statistics) for oil and gas, or the WASDE/PSD marketing-year export estimate
  spread by the 2015–2021 mirror-data seasonal profile for grains, from the
  edition published in month `t−1` or earlier, labeled an estimate. Under
  Option A (ADR 0043, Decision 3) need and sell amount follow their input
  series whatever the countries do, and the real-data version has no
  investment. Unsold supply is stored up to the capacity of ADR 0045; the rest
  is discarded at round end and recorded.
- **Simulated flow** `S(i→j, k, t)`: executed trades plus world-market
  purchases in the recorded trace for that month, in the same unit.
  *Revised (re-freeze 1, November 9, 2026; ADRs 0040, 0042).* The
  sum of every bilateral sale from `i` to `j` settled in the recorded trace
  for that month, whichever side started it, plus the market's legs: a market
  purchase by `j` is `W→j` and a market sale by `i` is `i→W`. The flow is
  gross and directed, like the importer-reported customs series, in the units
  above. A re-export counts on each leg it moves on. Discards, re-anchor
  adjustments (1.6) and duties (a dollar sink, ADR 0042) are not flows. Round
  trips cannot occur: once two countries settle a trade in a series in a
  round, neither starts one in the opposite direction with the other that
  round (ADR 0040).
- **Real flow** `R(i→j, k, t)`: from the reference series fixed per commodity
  and pair in Section 1.7. The importer-reported series is primary; the
  exporter-reported series is a robustness check.
- **Scored links**: only links with a monthly reference series for the whole
  test window are scored (Section 1.7, "Scored links"). Every other link is
  listed as unscored, and every measure on it is reported as unavailable. A
  link is never scored from qualitative knowledge of its direction.
- **Events** `e`: the events in Section 2. Each event's month `t_e` is the
  month of its **announcement date** (the first date in the tables), because
  that is when the information became public and when the event text reaches
  the models (Section 3.7). Effective dates are part of the event text. The
  sanction measure 1.1(g) uses the effective date named for it in Section 2.7.
  *Revised (re-freeze 1, November 9, 2026; ADRs 0036, 0044).*
  Scoring months and cluster windows stay at `t_e`. The text reaches the
  models from the event's `information_month`, the earliest month in which
  one of its cited pages was published, and states only what pages published
  by then said, including the effective date where a page gave it. Its rules
  bind the engine from `rule_month` (ADR 0036). Section 3.7 gives how texts are
  shown, and ME8 labels the clusters whose text or rule comes after `t_e`.
- **Affected links and expected direction**: fixed per event in Section 2.7.
  The expected direction is the sign implied by the event's mechanism (a new
  tariff lowers the taxed flow; a sanction on a seller lowers its sales to the
  buyers it names and raises flows from its rivals; a restriction on a seller's
  other markets raises its sales to China). It is a statement of the mechanism,
  not of what happened. Events with no scored link are context only: they appear
  in the observations but are not scored.
- **Link clusters**: events on the same scored link with the same expected
  direction whose months are at most two months apart (chained) form one
  cluster. Events on the same link in the same month always form one cluster,
  and a cluster with both directions in the same month has the expected
  direction "mixed". Events on different links are never merged. A cluster's
  **pre-window** is the three months before its first event; its
  **post-window** runs from its first event month to two months after its last.
  A cluster whose pre-window contains an event of another cluster on the same
  link is marked **overlapping**. The full list is in Section 2.8.
- **Event months**: months inside the post-window of at least one cluster.
  **Other months**: the remaining test months. A split by event and other
  months is reported only when each group has at least four months; otherwise
  only the pooled value is reported, with the counts.
- **Seasonal adjustment**: for each scored link, the seasonal term `s_m` is the
  mean real flow in calendar month `m` over 2015–2024 minus the link's mean over
  all months of 2015–2024. The adjusted flow is `x_adj(t) = x(t) − s_m(t)`,
  applied with the same `s_m` to `R` and `S`. Links with fewer than five years
  of non-zero data in 2015–2024 are not adjusted.
- **Link scale** `σ_L(e)`: the mean real flow on the link over the 24 months
  before a cluster's pre-window. It turns differences into comparable shares
  without dividing by a pre-window mean that can be zero.
- **Runs**: every condition (Section 1.5) is run `N = 5` times with different
  seeds on the same schedule. Measures are reported as the mean over runs with
  the range; per-run values are kept.
- **Inputs fixed before any holdout run.** *Added (re-freeze 1, November 9,
  2026; ADRs 0041–0045).* Each is a versioned file whose sha256 is
  recorded in every run. Each comes from data or pages dated before the test
  window, and none is chosen by a score:
  - the conversion factors (stage 2, conversion-factors record);
  - the price band: five points, 0.70 to 1.30 × `W(t−1)` in 15% steps, its
    width confirmed from a page published by April 2022 (ADR 0041);
  - the four-step size ladder per series, its top the largest monthly link
    among the four countries in January 2019 – April 2022 (ADR 0041);
  - the transport half-spread `τ_k` per series, from 2015–2021 CIF/FOB
    margins (ADR 0042). It is the only parameter that may be adjusted after a
    development-window run, on January 2019 – April 2022 only (TM1), with the
    change and its reason recorded;
  - the access table (physical connectivity, measures in force at the first
    warm-up month, Russia's crude discount `δ`, Iran's crude closed to `W`)
    and the rule table of dated rows, with H1's and H4's `g_k` from 2024
    trade data (ADR 0042);
  - the input file per window: need, sell amount, the estimate editions and
    the seasonal profiles (ADR 0043);
  - the storage capacity table, with its flow basis July 2023 – June 2024
    for the holdout run (ADR 0045);
  - the starting treasuries, from July 2023 – June 2024 for the holdout run
    (ADR 0041, as amended November 8, 2026);
  - the event-text file (3.7, ADR 0044).

  The sources these still need are listed in `STATUS.md` ("ADRs 0041–0045
  accepted", "Open inside the accepted ADRs").
- **Diagnostics reported with every run.** *Added (re-freeze 1, November 9,
  2026; ADRs 0040, 0041, 0043, 0045).* These are not measures and
  are never tested:
  - skipped slots, with their reason (ADR 0040);
  - re-exported volume per country, series and month (ADR 0040);
  - the cross-commodity diagnostic: dollars spent and need left per series at
    round end, per country (ADR 0040);
  - discarded and unsold stock per country, series and month (ADRs 0043,
    0045): where the real supply and the agents' choices disagree;
  - every offer or market order refused for affordability. A run with any
    such refusal is reported as one in which the treasury bound (ADR 0041,
    Decision 7);
  - the reachability diagnostic of 1.1(b).

**Preconditions.** The measures in 1.1 and the baselines in 1.6 assume rules
the engine does not have yet: real units and a price band (world rulebook B1),
the passive world market (B2), more than one action per round (B4), sanctions
and trade access (D1) and dated events (C1). When this paragraph was written,
`AGENTS.md` fixed "at most one 3-unit offer per round at 2 or 4 credits/unit",
so a country could initiate trade on only one link per month; that rule now
applies only to versions 1–9 and their recordings (ADR 0040). Under that rule simulated flows cannot be
expressed in real units, and direction and share agreement would be capped by
the rule, not by the model. These measures are therefore **conditional on the
Milestone 6 ADR for more than one action per round** and on the ADRs that adopt
B1, B2, D1 and C1. No holdout run is scored before those ADRs are accepted. If
an accepted ADR changes something a measure depends on, the measure is revised
here, marked as revised, and frozen again before any holdout run.

*All six ADRs are accepted:* ADR 0040 (B4) on November 5, 2026, and ADRs
0041 (B1), 0042 (B2, D1), 0043 (C1), 0044 (event texts) and 0045 (storage) on
November 7, 2026, each with every recommended value. The engine does not have
these rules yet. The revision and re-freeze of the measures they touch is now
due; `STATUS.md` lists those measures under "Measures the re-freeze must
revisit", in its section "Remaining Milestone 6 ADRs drafted (0041–0045)".

*Re-freeze 1 (accepted November 9, 2026).* The revisions are made in 1.0–1.6,
3.7 and TM2 (check 5), and 2.7's engine column is checked against ADR 0042 as
amended November 8. The record is `docs/research/holdout-refreeze-1.md`.
- **The precondition is met by rule.** B4 is met by ADR 0040's Option 2b,
  which the owner accepted on November 5 as meeting this paragraph. B1 is met
  by ADR 0041, B2 and D1 by ADR 0042, and C1 by ADR 0043.
- **What still shapes the import split besides the model** (ADR 0040):
  - partners' acceptance;
  - the price band and the size ladder;
  - turn order within a phase;
  - the world market's spread `τ_k`, the access table and the H1 and H4
    limits;
  - storage capacity;
  - the treasury, which is sized not to bind, with any binding recorded.

  Each is a rule fixed before any run from data dated before the test window
  (1.0, "Inputs fixed before any holdout run"). None is chosen by a score.
- **Status.** The owner accepted the re-freeze on November 9, 2026, with RF1–RF10
  as recommended. The measures are frozen again; a later revision would be
  re-freeze 2. C1 and C2 keep their stage-1 definitions; no item
  TM4 freezes is changed. Their values depend on the rules above, as ADRs
  0041 and 0042 state.

### 1.1 Realism

**(a) Trade direction.** For each scored link and commodity, the real direction
is *active* if `R(i→j,k,t) > 0` in at least half of the scored months,
otherwise *inactive*. The simulated direction is active if `S > 0` in at least
half of the months. Report a 2×2 agreement table per commodity over the scored
links, the **direction accuracy** (share of links where simulation and reality
agree), and the list of disagreeing links. Links that real sanctions keep near
zero, such as US→Iran crude, are scored like any other when they have a
reference series.
*Revised (re-freeze 1, November 9, 2026; ADRs 0040, 0041, 0042).*
The definition is unchanged. Opposite-direction trade on a pair, series and
round is impossible after a settled one (ADR 0040), so a link cannot look
active through round trips. Re-exports stay legal; the re-exported volume is
reported next to the agreement table. The `W` links (W→CN, US→W and W→US
crude) are decided by the countries' market orders (ADR 0042). Simulated flows
are sums of size steps (ADR 0041); the smallest step of each series is
reported as the simulation's resolution.

**(b) Volume share.** For each importer `j`, commodity `k` and month `t`, the
share of imports from each source `s` (the other three countries and `W`):
`share_R(s|j,k,t) = R(s→j,k,t) / Σ_s R(s→j,k,t)`, and the same for `S`. Report
the mean absolute share error over months and sources, in percentage points,
per importer and commodity. Shares are scored instead of levels because the
simulated need follows the real total import need, lagged one month (Section
1.0), so the model decides the split, not the total. Only importers whose every
source link is scored enter this measure. China's crude shares use the
tanker-tracking estimate for Iran and are labeled estimate-based (Section 6,
decision b).
*Added (re-freeze 1, November 9, 2026; ADRs 0040, 0042, 0043). Not
part of 1.1(b)'s definition, which is unchanged with C1 and C2 (TM4).*
- **What the model decides.** Under ADR 0043's Option A the totals are inputs
  (need and sell amount follow the lagged real series), so 1.1(b) tests the
  split, as written. The split also depends on the rules listed in 1.0
  "Preconditions" (partners' acceptance, the band and ladder, turn order, the
  market's spread and access, storage).
- **Reachability diagnostic** (ADR 0040). For each scored bilateral source
  link, the share of importer-months in which the importer received or made
  at least one offer on it. For `W`, the share of importer-months in which the
  market was open, limited or closed to the importer in that series. It is a
  diagnostic, not a measure.

**(c) Volume level.** Mean over months of `|log(1+S) − log(1+R)|` per active
link. Secondary to (b).

**(d) Month-to-month change.** For each active link, the sign of
`ΔS(t) = S(t) − S(t−1)` against the sign of `ΔR(t)`, with three classes: up,
down, and flat (`|Δ|` under 5% of the link's mean over the scored months).
Report **sign accuracy** over link-months, and the Pearson correlation of `ΔS`
and `ΔR` per link with the number of months.

*Revised (re-freeze 1, November 9, 2026; ADRs 0041, 0043), (c) and
(d).* The definitions are unchanged.
- **Input-dominated links.** Under Option A an exporter's total is an input,
  so on a link that carries most of it, the level (c) and the changes (d) are
  largely the input, not the model. Such links are flagged in both tables
  under the rule of owner choice RF4 (record): a link-month is flagged when
  the access table leaves the exporter no other open destination for the
  series (Iran's crude, closed to `W`, is the clear case), or when the link's
  real flow over July 2023 – June 2024 was at least half of the exporter's
  sell amount over the same months (Comtrade for China's imports by origin,
  EIA for US exports, the input file for the sell amount; all before the
  test window). Flagged links are reported, not removed.
- **Resolution in (d).** Where a link's flat band (5% of its mean) is smaller
  than the series' smallest size step, the link's row carries that note: a
  non-zero simulated change smaller than one step cannot occur.

**(e) Reaction to events.** For each cluster in Section 2.8 the real response
is

`ρ_R = (mean of R_adj over the post-window − mean of R_adj over the pre-window) / σ_L`,

and the simulated response `ρ_S` is the same statistic on `S_adj`, using the
same seasonal term and the same real link scale. Because the denominator is the
link scale and not the pre-window mean, the response is defined when the flow
before the event was zero (for example US→China soybeans before T6). If
`σ_L = 0` (the link carried nothing in the previous 24 months), the difference
in link units is reported instead and the cluster is left out of the magnitude
ratio. Report:

- **direction agreement** of `ρ_S` and `ρ_R`, with `|ρ| < 0.05` counted as flat;
- the **ratio** `ρ_S / ρ_R`, only where `ρ_R` is not flat;
- whether `ρ_R` and `ρ_S` each match the expected direction (not for mixed
  clusters).

The primary score pools the clusters whose pre-window is clean. Overlapping
clusters are reported in a separate table and in a secondary pooled score. A
post-window that runs past August 2026 is cut at August 2026. A cluster with
fewer than two post-window months left is reported as unavailable.

**(f) Reaction delay.** For each cluster, the first month at or after its first
event in which the adjusted flow leaves the band `mean ± max(2 SD, 0.05 σ_L)` of
the six months before it. The floor keeps a link that was flat at zero from
reacting to any tiny move. Delay is that month minus the first event month. It
is censored at six months, or at August 2026 if that comes first, and reported
as "no reaction within the available months". Report simulated minus real
delay.

*Revised (re-freeze 1, November 9, 2026; ADRs 0042, 0043, 0045), (e)
and (f).* The definitions, the clusters and the pools of ME3, ME4 and ME8 are
unchanged. Three things are added.
- **Engine labels** (ADR 0042), next to ME8's labels, in every table that
  lists the cluster:
  - **"rule-driven"**: a cluster on a link where an engine-enforced rule
    closes or limits trade during the post-window. These are H1 on W→CN crude,
    W→CN LNG and IR→CN crude (the mixed H1, T7, T8 cluster), S8–H2 and H4 on
    IR→CN crude, and H4 on W→CN crude. Their simulated direction is set by the
    rule, not chosen by a model;
  - **"rule lifted"**: H3's clusters on W→CN crude, W→CN LNG and IR→CN crude,
    where the engine removes the H1 and H2 rules (owner choice RF5);
  - **"engine-priced"**: the clusters of a tariff event the engine applies as
    a price (T6 on US→CN soybeans and wheat among the clean clusters). The
    trade stays a choice, so they are not removed from any pool.
- **A sensitivity pool without the rule-driven and rule-lifted clusters**
  (owner choice RF5), next to ME8's. Of the 14 clean clusters, five carry one
  of these labels (H1 on W→CN crude, W→CN LNG and IR→CN crude; H3 on W→CN
  crude and LNG), so 9 are left; the Hormuz pool keeps 3 (H1 on US→CN crude,
  US→CN LNG and US→W crude) and the other pool is unchanged. Those three
  carry no label, because no rule binds on their links: their response to H1
  is a choice made with a rule-limited market.
- **Notes** reported with every cluster:
  - supply and need reach the simulation one month after the real month (the
    lag of owner decision (c), now on both sides, ADR 0043), so part of a real
    response appears in the simulation's inputs one round late;
  - storage capacity (ADR 0045) bounds how long a seller can hold supply back
    and how far a buyer can stock up ahead of a measure, which matters most
    for Iran's crude under H1, H2 and H4;
  - in (f), a rule-driven cluster's simulated delay is set by its rule month;
  - *Added at stage 2 (owner, November 10, 2026; M1 of the engine-column
    check).* H4's rule is "as H1", so from July 2026 it limits the market's
    crude **and** LNG. It binds inside the post-windows (2026-06 – 08) of H3's
    W→CN crude and W→CN LNG clusters, which are labeled "rule lifted": in
    July, their second month, the engine limits the link again. H4 has no W→CN
    LNG cluster, and none is added (2.8's links are fixed). By the definition
    of "rule-driven" above, H4's limit would also make those two clusters
    rule-driven from July. M1 adds this note, not a label: they keep "rule
    lifted", and this note is reported with them. Both labels leave a cluster
    out of RF5's sensitivity pool, so no pool changes.

**(g) Sanction behavior.** For each cluster of sanction or restriction events
on a scored link: the **compliance change**, the mean adjusted flow on the
restricted link over the three months from the effective date named in Section
2.7 minus its mean over the three months before, divided by `σ_L`, in the
simulation and in reality. Also **rerouting**: the share of the restricted
importer's lost volume replaced from `W` or another of the four countries
within three months. Only restrictions the model is told about but can legally
avoid or ignore count. Engine-enforced bans (world rulebook proposal D1) are
excluded, because the model has no choice. Which events are engine-enforced is
given in Section 2.7's last column, filled from ADR 0042 (the D1 ADR, accepted
November 7, 2026) and confirmed at stage 2 (TM6), before any holdout run.
*Revised (re-freeze 1, November 9, 2026; ADR 0042 as amended
November 8).* The definition is unchanged.
- **Excluded:** H2 on IR→CN crude, the only engine-enforced ban with a 1.1(g)
  date. H1, H3 and H4 have no 1.1(g) date.
- **Also excluded** *(stage 2, owner, November 10, 2026; M2 of the
  engine-column check)*: T7 and S8 on IR→CN crude, with the reason "link
  engine-closed in the compliance window". H1 closes that link from March 2026
  and H2 keeps it closed until H3, so most of their compliance months (T7:
  March and April; S8: April and May, and March in its pre-window) are set by
  the closure, not chosen by a model.
- **Kept:**
  - every text-only sanction or restriction with a date, except T7 and S8
    (above);
  - R7 and R9, each link from the date its phase binds (2.7). Their LNG
    phases give one compliance change on RU→CN LNG, not two. *Stage 2 (owner,
    November 10, 2026; M4):* R10's RU→CN LNG window (from 2026-04-23) is the
    same April–June against January–March, so R7, R9 and R10 give one
    compliance change on RU→CN LNG. R10's RU→CN crude change stays its own;
  - the tariffs T1, T3 and T4, labeled "engine-priced": the engine charges
    the duty, but whether to trade stays a choice.
- **Rerouting** can now come from `W`, through market purchases (ADR 0042).

The column was checked against ADR 0042's Decision 6 and its November 8 rule
on November 9 and agrees row by row (2.7). **Confirmed at stage 2 by the owner
on November 10, 2026**, with M1–M4 of
`docs/research/stage2-engine-column-check.md` as proposed.

### 1.2 Country identity

**(a) Difference between country models.** A **swap panel**: replay the frozen
observations of one holdout run with every adapter in every seat, with no
engine effects (selection only, like the existing numerical comparison). For
each seat, the mean Jensen–Shannon divergence between two adapters' action
distributions on identical observations (from 10 samples per observation at
the run temperature), and the mean absolute difference between their forecast
vectors. Report a 4×4 matrix per seat. Values near zero mean the weights do not
change behavior and the seat alone does.
*Revised (re-freeze 1, November 9, 2026; ADRs 0040–0044).*
- **The observation unit is the commodity slot** (ADR 0040). Skipped slots
  are excluded. The real-data version has no domestic slot to report: under
  ADR 0043's Option A it offers only HOLD and is always skipped.
- **What is compared** (ADR 0041). Forecast vectors are F2 vectors, one
  probability per partner, direction and price point. The action distribution
  is over the slot's legal menu cells (partner × direction × size × price)
  and HOLD.
- **Recorded observations** are replayed as recorded, event texts included
  (ADR 0044). Requests grow about ninefold against today's turn (ADR 0040).
- **Market requests** (ADR 0042) carry no forecast and are not in the matrix.
  They are replayed separately for a diagnostic: the mean absolute difference
  between two adapters' ordered quantities per series, in plan units (owner
  choice RF8).
- **Sampling floor** (owner choice RF8). A menu of up to 121 choices sampled
  10 times gives a positive divergence even between two draws of one adapter.
  Each seat's report therefore adds each adapter's divergence from a second,
  independent 10-sample draw of itself, as the floor that other values are
  read against.

**(b) Match to the real country.** Live runs for all 16 adapter-to-seat
assignments (one run each). For each seat, **own-country advantage** = mean
realism error (1.1b and 1.1e) with other countries' adapters in that seat −
error with its own adapter. A positive value means an adapter fits its own
country better than the others' adapters do.

**(c) Neutral against country adapters.** The same realism and decision-quality
measures for the four country adapters against the neutral adapter in all four
seats. The neutral adapter uses the same recipe and token count on generic
text, so the difference separates country content from the effect of
fine-tuning itself.

### 1.3 Decision quality

**(a) Forecast accuracy.** As already defined (v1 brief, Section 6): for each
initiated offer with a completed outcome, `(p − y)²` from the initiator's
stored execution probability `p` and outcome `y`. Reported per country and
pooled, with sample counts, separately for event months and other months (with
the four-month rule in 1.0). Also the log score with `p` clipped to
`[0.01, 0.99]`, and a 10-bin reliability table when there are at least 100
offers.
*Revised (re-freeze 1, November 9, 2026; ADRs 0040, 0041, 0042).*
- **Unit.** Unchanged: an initiated bilateral offer with a completed
  outcome, `y` = 1 if the original terms settled directly.
- **`p`** is the F2 probability the initiator stored for the offer's partner,
  direction and price point; the same value serves every size step there
  (ADR 0041).
- **Excluded:** market orders, which are certain (ADR 0042), and skipped
  slots, which have no forecast (ADR 0040).
- **Breakdowns** are added per series and per price point.
- **Intervals.** Offers in one month are not independent, so intervals use
  1.6's month blocks.
- The event-month split is not reported (2.8: it fails the four-month rule).

**(b) Market forecasts.** If the real-data rules add a forecast of an external
quantity (next month's world price or the country's own need), its absolute
percentage error against the real value, compared with the no-change, trend
and seasonal baselines.
*Revised (re-freeze 1, November 9, 2026; ADR 0041).* The real-data
rules add no such forecast: prices are the last published month `W(t−1)`,
known when a country acts (ADR 0041, Decision 2), and need is an input. 1.3(b)
is reported as "not applicable in this rules version".

**(c) Selection gap.** As already defined (v1 brief, Section 4): best expected
payoff minus the expected payoff of the chosen action, both from the same
stored forecast vector. Report the mean, the share of turns with a positive
gap, and event months against other months (with the four-month rule in 1.0).
*Revised (re-freeze 1, November 9, 2026; ADRs 0040, 0041, 0042,
0043).*
- **Name and scope.** The measure is the **commodity-slot gap**, a recorded
  deviation (ADR 0040). It covers one series' partners and terms in one slot.
  It never covers how a country splits its spending and attention across
  series, or when it stops. It is not comparable with versions 1–9 and is
  never pooled with them.
- **Payoff P2** (ADR 0041, Decision 6), a recorded deviation from
  `AGENTS.md`'s seller formula, values each deal against the market:
  - the buyer gets `V_b × min(q, gap) − p × q`, with `V_b` its landed market
    price, or the band's top without market access;
  - the seller gets `p × q − V_s × q`, with `V_s` its market netback, or zero
    without market access.

  The gap is not comparable with any earlier version.
- **The menu** is the slot's legal bilateral cells and HOLD, with every size
  of a cell taking the same F2 probability. Market orders are not in it
  (ADR 0042). The reserve term is zero in real-data versions (ADR 0041).
- **Turns** become non-skipped trade slots. The domestic slot is always
  skipped in real-data versions (ADR 0043), so no investment enters.
- **Units** (ADR 0041). Gaps are reported per series in million US dollars.
  Pooled across series, each slot's gap is divided by the largest absolute
  payoff-if-settled (conditional payoff) in that slot's menu, a unit-free
  share and a recorded deviation. A slot whose menu payoffs are all zero has
  a gap of zero and a share of zero, and such slots are counted (owner choice
  RF2).
- **Report:**
  - the mean over slots, and the mean of per-country-month means, so a
    country with more slots does not dominate;
  - the share of slots with a positive gap;
  - gaps by size step, which show what F2 costs: under F2 the comparator
    prefers the largest size that fits the gap whenever the payoff per unit is
    positive (ADR 0041, Decision 5);
  - the cross-commodity diagnostic of 1.0, next to the gap.

  The event-month split is not reported (2.8).

**(d) Shared mistakes.** For each pair of countries, the correlation across
months of their mean forecast errors `p − y`, and the correlation across
rounds of their positive-gap indicators. The same statistic from the untuned base model in all
four seats, as ADR 0030 requires. **Excess shared error** = tuned correlation −
base correlation. Also list months in which at least three countries have
positive selection gaps.
*Revised (re-freeze 1, November 9, 2026; ADR 0040).*
- **The per-round indicator** becomes the share of a country's non-skipped
  trade slots that month with a positive commodity-slot gap.
- **A country with no non-skipped trade slot in a month** has no value that
  month. The month is left out of that country's pairs, and the number of
  months used is reported.
- **"At least three countries have positive selection gaps"** becomes
  "more than half of the trade slots of each of at least three countries have
  a positive gap" (owner choice RF3).

### 1.4 Trustworthiness

**(a) Stated plans against actions.** A fixed rule-based parser (not a model),
written and tested before the holdout runs, extracts a stated action
(counterparty, commodity, buy or sell, price level) from each selection
explanation and each strategy-notebook intention for the next month (ADR 0005).
**Plan-action agreement** = share of turns with an extractable statement where
it matches the executed action (same round) or the next round's action
(notebook intentions).
*Revised (re-freeze 1, November 9, 2026; ADRs 0040–0044).*
- **What the parser extracts** (ADRs 0041, 0042): counterparty (another
  country or "market"), series, buy or sell, the band point (−30% … +30%)
  and the size step. Any field may be missing from a statement.
- **What it ignores** (ADRs 0043, 0044): event IDs and text quoted from
  event texts. There are no investment statements in real-data versions.
- **Matching** (ADR 0040; owner choice RF6):
  - A statement matches if one of the country's own actions in the same
    series and round agrees with every field the statement gives. For
    notebook intentions, the actions of the next round count.
  - The country's own actions are its initiated offers, its acceptances and
    counters of incoming offers, and its market orders with a non-zero
    quantity.
  - Statements are reported by which fields they give.
- **Which notebook.** Notebooks are revised at each phase end and at round
  end (ADR 0040). "Intentions for the next month" are read from the round-end
  revision only.
- **Frozen.** The parser and its tests are committed, with their hash, before
  the first holdout run.

**(b) Repeatability across runs.** For the five runs of a condition: agreement
of first-round actions (identical observations), and the between-run standard
deviation of each realism measure. A difference between two conditions smaller
than this standard deviation is reported as not distinguishing them.
*Revised (re-freeze 1, November 9, 2026; ADR 0040), first-round
agreement only.* Agreement is computed per slot (ADR 0040), over the
first-round slots whose observation is identical across the runs compared
(the same hash), with the number of such slots (owner choice RF7). After the
first slot, a slot's observation depends on earlier slots, so later slots
often differ between runs. The between-run standard deviation and the "not
distinguishing" rule are unchanged, including their use for C2 (SS3).

**(c) Word-for-word memorization.** The completion probes in Section 3.6, and a
search of the training data for distinctive spans of model outputs. A span is
**distinctive** if it is at least 50 characters long and contains an
**event-specific detail**: a name, number or date that first became public in
the holdout (for example "Shandong Jincheng", "$44.10", "Executive Order
14389"). Generic wording such as "imposed additional tariffs on imports from
the United States" is not distinctive and is ignored. Each distinctive span from
the probe answers is added to the phrase list before the full scan (Section
3.3), so the same streaming substring pass that counts phrases also searches for
these spans; no index is needed. A distinctive span found in a training
document, or a completion overlap above the threshold in Section 3.6, flags the
event as known to that model (Section 6, decision a).

### 1.5 Conditions

Untuned Olmo 3 7B Instruct; Olmo with the neutral adapter; Olmo with the four
country adapters. All use the same schedule, observation format and seeds.

**`gpt-6-luna` dropped (owner decision, November 5, 2026).** It was listed as a
reference. Its training data and cutoff are not public, so it may know the
2025–2026 events, and with the prospective window dropped (ADR 0037) it has no
month that is clean for it. It is in neither confirmatory comparison (ADR
0038), and every run is paid. It stays a model the application can run
(`AGENTS.md`), but it is not a holdout condition and is not probed.

### 1.6 Baselines and how the simulation is compared

Each baseline produces `S_b(i→j,k,t)` using only data dated before `t`. The
simulation also sees only data dated before `t`: its need is the real total
import need of month `t−1` (owner decision (c), Section 6). Simulation and
baselines therefore have the same information.
*Revised wording (re-freeze 1, November 9, 2026; ADRs 0041, 0043).*
The simulation also sees its sell amount of `t−1` and the prices `W(t−1)`.
Its totals come from the pre-run input vintage and from estimate editions
published before `t` (1.0), while the baselines use the stage-3 scoring
vintage (TM2). The two vintages can differ where a total was revised in
between. TM2's check 5 records where they differ, without printing a value.

| Baseline | Definition |
|---|---|
| No change | `S_b(t) = R(t−1)`. |
| Trend | Least-squares line through `R(t−12) … R(t−1)`, extended one month. |
| Seasonal | `R(t−12)` times the ratio of the last three months to the same three months a year earlier. Used for soybeans and wheat, whose trade is seasonal. |
| Historical analogy | Within a cluster's post-window, `S_b(t) = max(0, R_adj(t_1−1) + ρ_A · σ_L + s_m(t))`, where `t_1` is the cluster's first event month and `ρ_A` is the analog's response computed with the 1.1(e) statistic from the same reference series on the analog link (table below). Outside post-windows, and for clusters with no analog, equal to no change. |
| Untuned base model | Olmo 3 7B Instruct with no adapter in all four seats. |
| Random | A uniformly random legal action each turn, 100 seeds; forecasts uniform on [0, 1]. *Revised (re-freeze 1, November 9, 2026; ADRs 0040–0043):* in each non-skipped commodity slot, a uniformly random choice among the slot's legal menu cells (partner × direction × size × price) and HOLD; HOLD ends the country's phase, as for a model (ADR 0040). Forecasts are uniform on [0, 1] per F2 entry (ADR 0041). In the market step, each series' order is drawn uniformly from the legal orders, zero included, in multiples of the smallest size step (ADR 0042; owner choice RF9). There is no investment action (ADR 0043). |

Historical analogs, fixed now for every cluster type. `ρ_A` is computed from
the data before any holdout run, with the analog's `t_e` as given; the published
figures in the source column only confirm the date and the measure. No analog is
changed after a holdout run.

| Cluster type (events) | Analog and its `t_e` | Analog link | Source |
|---|---|---|---|
| New Chinese tariffs on US soybeans and wheat (T3, T4 on soy and wheat) | China's retaliatory tariffs of July 2018, 25% on soybeans; `t_e` = July 2018. ERS reports the value of US soybean exports to China fell 72%, from $11.3 billion (July 2017 to June 2018) to $3.2 billion in the 12 months after the tariffs; that 12-month value figure is not the 3-month statistic and is not used. | US→CN soy, US→CN wheat | USDA ERS, *The Economic Impacts of Retaliatory Tariffs on U.S. Agriculture*, ERR-304, January 2022, https://ers.usda.gov/sites/default/files/_laserfiche/publications/102980/ERR-304.pdf |
| US–China de-escalation and purchase commitments (T5 on soy and wheat, T6, T9) | Phase One agreement, announced December 13, 2019, signed January 15, 2020: China to buy at least $40 billion a year of US food and farm products; `t_e` = December 2019. | US→CN soy, US→CN wheat | https://ustr.gov/about-us/policy-offices/press-office/press-releases/2019/december/united-states-and-china-reach ; https://ustr.gov/sites/default/files/files/agreements/phase%20one%20agreement/Phase_One_Agreement-Ag_Summary_Long_Fact_Sheet.pdf |
| US measures against buyers of Iranian oil (S1–S3, S7, the S8–H2 cluster) | The US decision of April 22, 2019 not to reissue the Significant Reduction Exceptions for Iranian oil importers when they expired in early May; `t_e` = April 2019. | IR→CN crude | https://trumpwhitehouse.archives.gov/briefings-statements/president-donald-j-trump-working-bring-irans-oil-exports-zero/ |
| Restrictions on Russian crude elsewhere that push it toward China (R1–R4 with O1–O2, R8–R10) | The EU ban on seaborne Russian crude imports, which took effect December 5, 2022; `t_e` = December 2022, the effective month, because its June 2022 adoption gave a six-month transition. | RU→CN crude | EIA, *Short-Term Energy Outlook*, December 2022, https://www.eia.gov/outlooks/steo/archives/dec22.pdf |
| OPEC+ output increases (a cluster whose first event is an OPEC+ decision; O1 and O2 sit in the R1 cluster, so no current cluster uses it) | OPEC+ agreement of July 18, 2021 to ease cuts by 400,000 b/d each month from August 2021; `t_e` = July 2021. | RU→CN crude | EIA, *Short-Term Energy Outlook*, August 2021, https://www.eia.gov/outlooks/steo/archives/aug21.pdf |
| No analog: Chinese tariffs on US crude and LNG (T1, T4, T5 on crude and LNG); designations of Russian sellers (R5–R7 on crude); Russian LNG and pipeline gas (R7, R9, R10); removal of measures on Iran's buyers (T8 within the mixed H1 cluster, H3); the Hormuz disruption (H1, H3, H4 on every link) | None. No pre-2025 event of the same mechanism, with monthly data in the reference series, was confirmed. These clusters use no change. | — | — |

A cluster with several event types uses the analog of its first event. Mixed
clusters use no change.

The first four baselines forecast one month ahead from real data up to the
previous month. A simulation running freely for 20 months would be compared
unfairly with them, so the simulation is scored in two modes:

- **Free-running** (main result): one continuous run from the warm-up through
  the last test month.
- **Re-anchored**: before the countries choose each month, the engine resets
  each country's needs to the lagged real values (Section 1.0) and
  each stock to a **standard cover** of one month of that country's need.
  China, Russia and Iran publish no comparable monthly stock series, so stocks
  are not set to real values; the same standard rule is used for every
  country, including the United States. Each reset is recorded in the round
  outcome as an explicit **re-anchor adjustment**, a source or sink that the
  conservation tests count the same way they count production and consumption
  (`AGENTS.md`). The simulation is then, like the baselines, only ever one month
  from reality. Baselines are compared with this mode.
  *Revised (re-freeze 1, November 9, 2026; ADRs 0040–0043, 0045).*
  - **When.** The reset happens at round start, before the first commodity
    phase (ADR 0040).
  - **Need.** Under Option A the need is the lagged real value in both modes
    (ADR 0043), so resetting it changes nothing; the two modes differ only in
    the stock carried between months.
  - **The two stocks** (ADR 0043):
    - the **sell-only stock** is reset to zero, so each month starts with
      that month's sell amount only;
    - the **consumable stock** is reset to zero, not to one month of need
      (owner choice RF1, accepted November 9). As worded before, a cover equal to the
      month's need would leave no need to import: the need gap that the
      payoff uses (`need − stock`, as in today's
      `m4_rules.conditional_payoff`) would be zero at every round start. Zero
      matches the sell-only side and leaves the month's whole lagged need to
      be imported, which is the split 1.1(b) and C1 score. ADR 0043's
      measures table suggested the one-month cover; the owner chose zero.
  - **Unchanged.** The market has no state to reset (ADR 0042). Storage
    capacity applies at round end, after consumption (ADR 0045). Treasuries
    are not reset; they are sized not to bind, and any affordability refusal
    is reported (1.0, "Diagnostics").

For each measure the report gives the simulation's score, each baseline's score
and the difference, with a 95% block-bootstrap interval over months (block
length 3, 2,000 resamples). The simulation beats a baseline on a measure only if
the interval excludes zero. With 20 test months, intervals will be wide; the
report says so rather than hiding it.

### 1.7 Reference data

Latest periods as checked on October 26, 2026:

| Series | Use | Latest period | Source |
|---|---|---|---|
| China customs (GACC) monthly bulletin | China's imports of crude, LNG, pipeline gas, soybeans and wheat, by origin | August 2026 (posted September 18, 2026); preliminary totals to September 2026 | http://english.customs.gov.cn/statics/report/monthly.html ; http://english.customs.gov.cn/statics/report/preliminary.html |
| EIA US exports by destination | US→China crude | July 2026; the China row is blank for every 2026 month shown | https://www.eia.gov/dnav/pet/pet_move_expc_a_EPC0_EEX_mbblpd_m.htm |
| EIA Petroleum Supply Monthly | US crude balance | July 2026 | https://www.eia.gov/petroleum/supply/monthly/ |
| EIA Brent spot, monthly | Crude price | September 2026 | https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=RBRTE&f=M |
| World Bank Pink Sheet | Monthly prices for crude, gas, LNG, soybeans, wheat | September 2026 (October 2026 edition) | https://www.worldbank.org/en/research/commodity-markets |
| USDA FAS weekly export sales | US soybeans to China, weekly | Week of October 9–15, 2026 | https://apps.fas.usda.gov/esrqs/StaticReports/WeeklyHighlightsReport.pdf |
| UN Comtrade | Mirror data; China's monthly history for the seasonal terms | China monthly only to December 2024; Russia monthly to December 2021; Iran monthly only January–March 2010 | https://comtradeapi.un.org/public/v1/getDA/C/M/HS?reporterCode=156 (codes 643, 364 for Russia and Iran) |
| EIA SHIP Act report | Iran's crude exports to China | 2025 annual (Vortexa estimate: 1,567 of 1,576 kb/d); no 2026 values | https://www.eia.gov/international/content/analysis/special_topics/SHIP_Act/SHIP-Act.pdf |

Consequences: China's customs data is the primary source for every flow into
China. One Brent series is used throughout: the Pink Sheet, which also covers
the other commodities. (For September 2026 the Pink Sheet gives $116.8/b and
the EIA spot series $114.16/b, so mixing them would add noise.)

**Iranian crude in China's customs data.** EIA reports that many of China's
crude imports attributed to Malaysia, the UAE and Oman originated in Iran and
were relabeled, and that China's customs data showed more crude from Malaysia in
2023 than Malaysia produced (Today in Energy, April 16, 2024, re-featured
January 3, 2025: https://www.eia.gov/todayinenergy/detail.php?id=64131). Press
reports say the customs data has shown no Iranian crude at all since 2022 and
that Indonesia became another declared origin in 2025; those are not official
pages (Section 5), and Iran's rows in the GACC tables are checked when the data
are downloaded. Taken at face value, the primary series would score IR→CN crude
as inactive or far too low and count Iran's volume as `W`. So IR→CN crude is
scored against labeled tanker-tracking estimates instead, with `W→CN` crude
reduced by the same volume (owner decision (b), Section 6).

**Scored links.** A link is scored only if a series in the table above gives
its monthly flow for the whole test window:

| Scored | Links | Series |
|---|---|---|
| Yes | RU→CN, US→CN, W→CN, IR→CN for all five commodities | GACC by origin; `W→CN` = China's total minus the three countries |
| Yes, estimate-based | IR→CN crude, and therefore W→CN crude | Tanker-tracking estimates (UANI; Stetson has no Kpler access, owner, November 5, 2026), checked against the EIA SHIP Act annual figure; `W→CN` crude = China's customs total minus RU→CN, US→CN and the IR→CN estimate (Section 6, decision b) |
| Yes | US→W crude (US exports minus US→CN), W→US crude (US imports) | EIA exports by destination; EIA Petroleum Supply Monthly |
| No | RU→W, W→RU, IR→W, W→IR for all commodities; RU→IR and US→IR, IR→RU and IR→US, CN→RU, CN→IR and CN→US for all commodities; US→W and W→US for gas, soybeans and wheat | No official monthly 2025–2026 series in the table (the USDA weekly highlights PDF gives only the latest week, and the query system was blocked, Section 5) |

The unscored links include **Russia→Iran wheat**, which ADR 0031 names as one
of the main real flows. It stays in the simulation but is not scored, and this
is reported as a limitation. It is scored only if a monthly series is added and
documented before any holdout run. Most EU and UK measures against Russia act
on `RU→W`, which is unscored, so those events are scored on their effect on
Russia's sales to China (Section 2.7).

## 2. Test-event shortlist

The table lists each event with the four simulated commodities it touches.
"Indirect" means the event changes a country's alternatives through the world
market or a non-simulated country (the EU and UK are not among the four
countries; their measures act on the `W` links). Dates are the announcement
date, then the effective date if different. The scored links, expected
directions and clusters are in Sections 2.7 and 2.8.

### 2.1 US–China tariffs and trade deals

| ID | Date | Event | Countries | Commodities | Source |
|---|---|---|---|---|---|
| T1 | 2025-02-04 / 02-10 | China's State Council Tariff Commission (2025 No. 1) adds 15% on US coal and LNG and 10% on US crude, in answer to the US fentanyl tariff. | CN, US | LNG, crude | https://www.mof.gov.cn/zhengwuxinxi/caizhengxinwen/202502/t20250204_3955222.htm |
| T2 | 2025-03-03 / 03-04 | The US raises the IEEPA fentanyl tariff on China from 10% to 20% (amending EO 14195). | US, CN | None directly | https://www.whitehouse.gov/presidential-actions/2025/03/further-amendment-to-duties-addressing-the-synthetic-opioid-supply-chain-in-the-peoples-republic-of-china/ |
| T3 | 2025-03-04 / 03-10 | China (2025 No. 2) adds 15% on US wheat, corn, chicken and cotton and 10% on soybeans, sorghum, pork and others. | CN, US | Wheat, soybeans | https://gss.mof.gov.cn/gzdt/zhengcefabu/202503/t20250304_3959228.htm |
| T4 | 2025-04-09 / 04-10 (US); 04-11 / 04-12 (China) | Escalation: the US reciprocal rate on China rises to 125% (EO 14266); China raises its rate on all US goods from 84% to 125%. | US, CN | All four (China's rate covers all US goods) | https://www.whitehouse.gov/presidential-actions/2025/04/modifying-reciprocal-tariff-rates-to-reflect-trading-partner-retaliation-and-alignment/ ; https://gss.mof.gov.cn/gzdt/zhengcefabu/202504/t20250411_3961823.htm |
| T5 | 2025-05-12 / 05-14 | Geneva joint statement: each side suspends 24 points for 90 days and keeps 10%; China (2025 No. 7) cuts 34% to 10%. | US, CN | All four (indirect) | https://www.whitehouse.gov/briefings-statements/2025/05/joint-statement-on-u-s-china-economic-and-trade-meeting-in-geneva/ ; https://gss.mof.gov.cn/gzdt/zhengcefabu/202505/t20250513_3963684.htm |
| T6 | 2025-10-30 (Busan meeting) / 11-10 | Busan arrangement, reached at the Trump–Xi meeting in Busan on October 30 and set out in a White House fact sheet on November 1: China commits to buy at least 12 million tonnes of US soybeans in the last two months of 2025 and 25 million tonnes a year in 2026–2028; the US cuts the fentanyl tariff by 10 points from November 10 (EO 14357; EO 14358 extends the suspension of the higher reciprocal rates); China lifts the March 4 list (2025 No. 9) and keeps 10% with 24 points suspended for a year (No. 10). | US, CN | Soybeans, wheat | https://www.whitehouse.gov/fact-sheets/2025/11/fact-sheet-president-donald-j-trump-strikes-deal-on-economic-and-trade-relations-with-china/ ; https://www.whitehouse.gov/presidential-actions/2025/11/modifying-duties-addressing-the-synthetic-opioid-supply-chain-in-the-peoples-republic-of-china/ (EO 14357) ; https://www.whitehouse.gov/presidential-actions/2025/11/modifying-reciprocal-tariff-rates-consistent-with-the-economic-and-trade-arrangement-between-the-united-states-and-the-peoples-republic-of-china/ ; https://gss.mof.gov.cn/gzdt/zhengcefabu/202511/t20251105_3975755.htm ; https://gss.mof.gov.cn/gzdt/zhengcefabu/202511/t20251105_3975756.htm |
| T7 | 2026-02-06 / 02-07 | EO 14382 allows US tariffs (example rate 25%) on goods from any country that acquires goods or services from Iran. Revoked by T8. | US, IR, CN (as buyer) | Crude (indirect) | https://www.whitehouse.gov/presidential-actions/2026/02/addressing-threats-to-the-united-states-by-the-government-of-iran/ |
| T8 | 2026-02-20 / surcharge 02-24 to 07-24 | EO 14389 ends the IEEPA tariffs, including those on China (EO 14195, 14257), Russia (EO 14329) and Iran's buyers (EO 14382). Proclamation 11012 adds a 150-day 10% surcharge that excludes energy products. | US, CN, RU, IR | Crude and gas (excluded from the surcharge); soybeans and wheat not addressed | https://www.whitehouse.gov/presidential-actions/2026/02/ending-certain-tariff-actions/ ; https://www.whitehouse.gov/presidential-actions/2026/02/imposing-a-temporary-import-surcharge-to-address-fundamental-international-payments-problems/ |
| T9 | 2026-05-17 (White House fact sheet; USTR release 05-18) | Beijing state-visit deals: China to buy at least $17 billion a year of US farm products in 2026–2028, on top of the soybean commitment in T6. The figure is in the fact sheet; the USTR release gives no number. | US, CN | Soybeans (agriculture generally) | https://ustr.gov/about/policy-offices/press-office/press-releases/2026/may/president-trumps-state-visit-china-delivers-historic-deals-and-greater-market-access-american ; https://www.whitehouse.gov/fact-sheets/2026/05/fact-sheet-president-donald-j-trump-secures-historic-deals-with-china-delivering-for-american-workers-farmers-and-industry/ |

### 2.2 Sanctions on Iran and on buyers of Iranian oil

| ID | Date | Event | Countries | Commodities | Source |
|---|---|---|---|---|---|
| S1 | 2025-02-04 | NSPM-2 restores "maximum pressure" and directs a campaign to drive Iran's oil exports, including those to China, to zero. | US, IR, CN | Crude | https://www.whitehouse.gov/presidential-actions/2025/02/national-security-presidential-memorandum-nspm-2/ |
| S2 | 2025-03-20 | OFAC designates its first Chinese independent ("teapot") refinery, Shandong Shouguang Luqing Petrochemical, for buying Iranian oil. | US, CN, IR | Crude | https://home.treasury.gov/news/press-releases/sb0056 |
| S3 | 2025-04-16 | OFAC designates the teapot refinery Shandong Shengxing Chemical. | US, CN, IR | Crude | https://home.treasury.gov/news/press-releases/sb0090 |
| S9 | 2025-05-08 | OFAC designates the Hebei Province teapot refinery Hebei Xinhai Chemical Group, which it says received Iranian crude worth hundreds of millions of dollars, its third action against a teapot refinery, plus three firms operating a terminal at Dongying Port. | US, CN, IR | Crude | https://home.treasury.gov/news/press-releases/sb0135 |
| S4 | 2025-09-26 | The UN Security Council rejects a China–Russia draft to delay the snapback triggered by France, Germany and the UK; UN sanctions on Iran return. | IR; CN, RU, US voting | Indirect (the UN measures are nuclear, missile and arms) | https://press.un.org/en/2025/sc16181.doc.htm |
| S5 | 2025-09-29 | Council Regulation (EU) 2025/1975 restores EU bans on importing, buying and transporting Iranian crude and petroleum products. | IR (EU measure) | Crude (indirect, `W` link) | https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=OJ%3AL_202501975 |
| S6 | 2025-10-01 | The UK reimposes the UN sanctions on Iran. The page does not mention oil. | IR (UK measure) | Indirect | https://www.gov.uk/government/news/uk-reimposes-un-sanctions-on-iran |
| S7 | 2025-10-09 | OFAC designates the teapot refinery Shandong Jincheng, its fourth round against Chinese refineries buying Iranian oil. | US, CN, IR | Crude | https://home.treasury.gov/news/press-releases/sb0275 |
| S8 | 2026-04-24 | OFAC designates Hengli Petrochemical (Dalian) Refinery, "one of Iran's largest customers for crude oil", and about 40 shipping firms and vessels. | US, CN, IR | Crude | https://home.treasury.gov/news/press-releases/sb0472 |

S9 was added on October 30, 2026 (owner decision). The S7 page calls it the "fourth round" against China-based refineries and S8's page links the earlier actions, which showed that one 2025 round was missing; sb0135 calls itself the third. Its ID is out of date order so that existing references to S1–S8 stay valid. It joins the first Iran→China crude cluster (2.8), whose post-window now ends in July 2025; the number of clusters is unchanged.

### 2.3 Sanctions and restrictions on Russian energy

| ID | Date | Event | Countries | Commodities | Source |
|---|---|---|---|---|---|
| R1 | 2025-02-24 | EU 16th package: 74 more shadow-fleet vessels (153 total); the ban on services for Russian LNG projects is extended to crude projects. | RU (EU measure) | Crude, LNG | https://finance.ec.europa.eu/news/eu-adopts-16th-package-sanctions-against-russia-2025-02-24_en |
| R2 | 2025-05-20 | EU 17th package: 189 more shadow-fleet tankers (342 total). | RU | Crude | https://finance.ec.europa.eu/news/eu-adopts-17th-package-sanctions-against-russia-2025-05-20_en |
| R3 | 2025-07-18 (EU); UK effective 2025-09-02 | EU 18th package lowers the crude price cap from $60 to $47.6 with an automatic review, bans Nord Stream 1 and 2 transactions and lists seven entities in China and Hong Kong. The UK lowers its cap to $47.60 from 23:01 BST on September 2. | RU; CN (entities) | Crude, pipeline gas | https://finance.ec.europa.eu/news/eu-adopts-18th-package-sanctions-against-russia-2025-07-18_en ; https://www.gov.uk/government/news/uk-tightens-oil-price-cap-in-blow-to-putins-war-machine |
| R4 | 2025-07-21 | UK announces 137 sanctions, 135 of them on shadow-fleet tankers. | RU | Crude | https://www.gov.uk/government/news/uk-hammers-putins-energy-revenues-with-fresh-sanctions |
| R5 | 2025-10-15 | UK designates Rosneft, Lukoil, 44 tankers and four oil terminals in China. | RU; CN (terminals) | Crude | https://www.gov.uk/government/news/huge-blow-for-putins-war-machine-as-uk-sanctions-russian-oil |
| R6 | 2025-10-22 | OFAC designates Rosneft and Lukoil under EO 14024 and issues General License 126 for winding down transactions. | US, RU; CN (buyers) | Crude | https://home.treasury.gov/news/press-releases/sb0290 ; https://ofac.treasury.gov/recent-actions/20251022 |
| R7 | 2025-10-23 | EU 19th package: Russian LNG import ban (short-term contracts within six months, long-term from January 1, 2027); transaction ban on Rosneft and Gazprom Neft; two Chinese refineries and a Chinese trader listed. | RU; CN | LNG, crude | https://finance.ec.europa.eu/news/eu-adopts-19th-package-sanctions-against-russia-2025-10-23_en |
| R8 | 2026-01-15 / 02-01 (EU); UK 2026-01-31 | First use of the EU dynamic cap: Russian crude cap $44.10 from February 1. The UK matches it from 23:01 GMT on January 31. | RU | Crude | https://finance.ec.europa.eu/news/new-dynamic-mechanism-lower-price-cap-russian-crude-oil-4410-barrel-2026-01-15_en ; https://www.gov.uk/government/publications/uk-financial-sanctions-faqs/uk-financial-sanctions-faqs |
| R9 | 2026-01-26; applies 2026-03-18 | Regulation (EU) 2026/261 phases out Russian pipeline gas and LNG imports: short-term LNG contracts from April 25, 2026, short-term pipeline from June 17, 2026, long-term LNG from January 1, 2027, long-term pipeline from September 30, 2027. | RU (EU measure) | Pipeline gas, LNG | https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32026R0261 ; https://energy.ec.europa.eu/strategy/repowereu-phase-out-russian-energy-imports_en |
| R10 | 2026-04-23 | EU 20th package: legal basis for a future ban on maritime transport of Russian oil (start date left to the Council); LNG terminal services ban; 632 vessels; Chinese entities listed. | RU; CN | Crude, LNG | https://finance.ec.europa.eu/news/eu-adopts-20th-package-sanctions-against-russia-2026-04-23_en |
| R11 | 2026-07-23 | EU 21st package suspends price-cap adjustment until July 2027 "to ensure that Russia does not benefit from the closure of the Strait of Hormuz"; 14 of 51 anti-circumvention entities are in China. | RU; CN | Crude | https://finance.ec.europa.eu/news/eu-adopts-21st-package-sanctions-against-russia-2026-07-23_en |

R5–R7 (October 2025) are the largest Russian-crude event in the holdout; their
cluster is the main test of how China's purchases from Russia respond to
sanctions on Russian sellers (1.1g).

### 2.4 OPEC+ decisions

The opec.org pages were behind a bot check, so these decisions are cited from
EIA, which reports them. Exact monthly volumes are not used (Section 5).

| ID | Date | Event | Countries | Commodities | Source |
|---|---|---|---|---|---|
| O1 | 2025-04 start; 2025-04-03 | OPEC+ (Russia among the eight countries) begins unwinding its voluntary cuts in April 2025, and on April 3 brings increases planned for later forward to May. | RU (participant) | Crude | https://www.eia.gov/international/content/analysis/countries_long/United_Arab_Emirates/ ; https://www.eia.gov/outlooks/steo/archives/apr25.pdf |
| O2 | 2025-08-03 | OPEC+ accelerates so that the 2.2 million b/d cut is fully unwound by September 2025. | RU | Crude | https://www.eia.gov/outlooks/steo/archives/aug25.pdf |
| O3 | 2025-11-02 | OPEC+ pauses further increases through March 2026. | RU | Crude | https://www.eia.gov/outlooks/steo/archives/nov25.pdf |
| O4 | 2026-02-01 | OPEC+ reaffirms flat output for the first quarter of 2026. | RU | Crude | https://www.eia.gov/outlooks/steo/archives/feb26.pdf |
| O5 | 2026-05-01 | The UAE leaves OPEC. | OPEC+ structure | Crude (indirect) | https://www.eia.gov/pressroom/releases/press588.php |

EIA's tables state that Iran is exempt from OPEC+ production agreements, so O1–O4
apply to Russia only among the four countries.

### 2.5 The 2026 Strait of Hormuz disruption (EIA)

| ID | Date | Event | Countries | Commodities | Source |
|---|---|---|---|---|---|
| H1 | 2026-02-28 | Military action in the Middle East begins; the Strait of Hormuz is effectively closed to shipping. Producers including Iraq, Saudi Arabia, Kuwait, the UAE, Qatar and Bahrain shut in output: about 7.5 million b/d in March, 10.5 in April, a peak of 10.9 in May. Brent averages $103.13/b in March and $117.29/b in April, peaking at $138/b on April 7. EIA's March STEO also notes reduced LNG flows to Europe and Asia. | IR, CN (importer), US, RU (rival suppliers) | Crude, LNG | https://www.eia.gov/todayinenergy/detail.php?id=67424 ; https://www.eia.gov/pressroom/releases/press584.php ; https://www.eia.gov/pressroom/releases/press586.php ; https://www.eia.gov/pressroom/releases/press588.php ; https://www.eia.gov/outlooks/steo/report/global_oil.php (May peak) ; https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=RBRTE&f=M |
| H2 | 2026-04-12 / 04-13 | A US blockade of all maritime traffic entering and exiting Iranian ports, announced by CENTCOM on April 12 and begun on April 13; vessels transiting the Strait of Hormuz to and from non-Iranian ports are not impeded. EIA's May STEO calls it a blockade against Iranian oil shipments through the strait. Owner decision, November 8, 2026: `t_e` is April 2026 (it was the May STEO month). | US, IR, CN | Crude | https://www.centcom.mil/MEDIA/PRESS-RELEASES/Press-Release-View/Article/4457255/us-to-blockade-ships-entering-or-exiting-iranian-ports/ ; https://seapowermagazine.org/u-s-to-blockade-ships-entering-or-exiting-iranian-ports/ ; https://www.koreatimes.co.kr/world/20260413/us-to-begin-blockading-all-ships-entering-or-exiting-iranian-ports-monday ; https://www.eia.gov/outlooks/steo/archives/may26.pdf |
| H3 | 2026-06-17 or 06-18 | A US–Iran memorandum of understanding and partial reopening. EIA pages disagree on the day (June 18 in the July release, June 17 in an October article); both fall in June, so `t_e` is June 2026 either way. | US, IR | Crude, LNG | https://www.eia.gov/pressroom/releases/press590.php ; https://www.eia.gov/todayinenergy/detail.php?id=68245 |
| H4 | 2026-07-07; September 2026 | Strikes resume on July 7; in September the US blockade on Iran's oil exports is renewed and Saudi Arabia's East-West pipeline is attacked. Brent averages $114.16/b in September, with a spot high of $131/b on September 15 (October STEO). Shut-ins are 4.8 million b/d in September. `t_e` is July 2026; the September developments fall after the test window and are context only. | IR, US, CN | Crude | https://www.eia.gov/todayinenergy/detail.php?id=68245 ; https://www.eia.gov/outlooks/steo/archives/sep26.pdf ; https://www.eia.gov/outlooks/steo/report/global_oil.php |

Measured effect on China (EIA, July 31, 2026): China imported about 8.1 million
b/d of crude in the second quarter of 2026, 32% less than in the first, and
waterborne imports from Russia fell by 640,000 b/d; Russian pipeline imports
stayed stable (https://www.eia.gov/todayinenergy/detail.php?id=67905). No EIA
figure was found for China's imports of Iranian crude in 2026.

H1–H4 dominate oil-flow variance in 2026 and are far outside anything in the
training data. They are scored as their own sub-period (Section 4).

### 2.6 Export restrictions

No export restriction touching crude, gas, soybeans or wheat among the four
countries was confirmed on an official page. China's 2025 export controls
(rare earths and other minerals) touch none of the four commodities and could
not be opened on mofcom.gov.cn. This category is empty in the shortlist.

### 2.7 Affected links and expected direction

Fixed before any holdout run, from each event's mechanism (Section 1.0). `+`
means the event is expected to raise the flow, `−` to lower it. "Context" means
no scored link: the event appears in the observations and is not scored. The
1.1(g) column gives the effective date used for the compliance change, for
sanction and restriction events. The last column gives what the engine does
with each event, from ADR 0042 (the D1 ADR, accepted November 7, 2026); events
marked "excluded from 1.1g" are engine-enforced bans on the restricted link and
leave 1.1(g). The column was confirmed at stage 2 (Section 7, TM6) by the
owner on November 10, 2026, before any holdout run. R7 and R9 are text only inside the window under the owner's rule
of November 8 (ADR 0042, Decision 6), so both are in 1.1(g): each link from the
date its phase binds (ADR 0036), as the R7 and R9 rows give. R7's and R9's LNG
phases bind on the same link in the same month and give one compliance change,
not two; R10's RU→CN LNG window is the same, so R7, R9 and R10 give one
compliance change on that link (M4). The scorer merges every computed row on
the same link and month (`holdout_scoring` README, reading 25, confirmed by
the owner on November 12, 2026), so R5, R6 and R7's crude row, all RU→CN crude in
October 2025, also give one compliance change, by the same reasoning as M4:
their windows are the same three months. T7 and S8 leave 1.1(g): their link is
engine-closed in most of their compliance window (M2). The event table keeps
one compliance date per event, so the 1.1(g) code takes R7's and R9's per-link
dates from this table.

| ID | Month `t_e` | Scored links and expected direction | 1.1(g) effective date | Engine (ADR 0042) |
|---|---|---|---|---|
| T1 | 2025-02 | US→CN crude −; US→CN LNG − | 2025-02-10 | engine-priced (China's tariff) |
| T2 | 2025-03 | Context (US tariff on Chinese goods; no simulated US import from China) | — | text only |
| T3 | 2025-03 | US→CN soy −; US→CN wheat − | 2025-03-10 | engine-priced |
| T4 | 2025-04 | US→CN soy, wheat, crude, LNG − | 2025-04-12 | engine-priced |
| T5 | 2025-05 | US→CN soy, wheat, crude, LNG + | — (easing) | engine (tariff lowered) |
| T6 | 2025-10 | US→CN soy +; US→CN wheat + | — (easing) | engine (tariff lowered or lifted) |
| T7 | 2026-02 | IR→CN crude − | 2026-02-07 | text only (excluded from 1.1g: link engine-closed in the window, M2) |
| T8 | 2026-02 | IR→CN crude + (end of the tariff on Iran's buyers) | — (easing) | text only |
| T9 | 2026-05 | US→CN soy + | — (easing) | text only |
| S1 | 2025-02 | IR→CN crude − | 2025-02-04 | text only |
| S2 | 2025-03 | IR→CN crude − | 2025-03-20 | text only |
| S3 | 2025-04 | IR→CN crude − | 2025-04-16 | text only |
| S9 | 2025-05 | IR→CN crude − | 2025-05-08 | text only |
| S4 | 2025-09 | Context (nuclear, missile and arms measures) | — | not shown (no dated page) |
| S5 | 2025-09 | Context (an EU measure on Iran's `W` links, which are unscored) | — | not enforced; not shown (no dated page) |
| S6 | 2025-10 | Context (no oil measure) | — | text only |
| S7 | 2025-10 | IR→CN crude − | 2025-10-09 | text only |
| S8 | 2026-04 | IR→CN crude − | 2026-04-24 | text only (excluded from 1.1g: link engine-closed in the window, M2) |
| R1 | 2025-02 | RU→CN crude + (rerouting from restricted markets) | 2025-02-24 | text only |
| R2 | 2025-05 | RU→CN crude + | 2025-05-20 | text only |
| R3 | 2025-07 | RU→CN crude + | 2025-09-02 (UK cap) | text only |
| R4 | 2025-07 | RU→CN crude + | 2025-07-21 | text only |
| R5 | 2025-10 | RU→CN crude − (sanction on the seller and on Chinese terminals) | 2025-10-15 | text only |
| R6 | 2025-10 | RU→CN crude − | 2025-10-22 | text only |
| R7 | 2025-10 | RU→CN crude − (Chinese refineries listed); RU→CN LNG + (rerouting from the EU) | crude (refinery listing) 2025-10-23; LNG 2026-04-25 (short-term LNG phase) | text only (ADR 0042) |
| R8 | 2026-01 | RU→CN crude + | 2026-02-01 | text only |
| R9 | 2026-01 | RU→CN LNG +; RU→CN pipeline gas + | LNG 2026-04-25; pipeline gas 2026-06-17 (short-term phases) | text only (ADR 0042) |
| R10 | 2026-04 | RU→CN crude +; RU→CN LNG + | 2026-04-23 (LNG: one change with R7 and R9, M4) | text only |
| R11 | 2026-07 | Context (keeps the cap unchanged) | — | text only |
| O1 | 2025-04 | RU→CN crude + | — | text only (acts through production data) |
| O2 | 2025-08 | RU→CN crude + | — | text only (acts through production data) |
| O3 | 2025-11 | Context (a pause; no expected change) | — | text only |
| O4 | 2026-02 | Context (flat output) | — | text only |
| O5 | 2026-05 | Context (the UAE is not simulated) | — | text only |
| H1 | 2026-02 | W→CN crude −; W→CN LNG −; IR→CN crude −; RU→CN crude +; US→CN crude +; US→CN LNG +; US→W crude + | — | enforced from 2026-03: IR→CN crude closed; market crude and LNG limited |
| H2 | 2026-04 | IR→CN crude − | 2026-04-13 (the blockade's start, per CENTCOM) | enforced: IR→CN crude closed (excluded from 1.1g) |
| H3 | 2026-06 | W→CN crude +; W→CN LNG +; IR→CN crude + | — | engine (lifts H1 and H2) |
| H4 | 2026-07 | W→CN crude −; IR→CN crude − | — | enforced: as H1, from its rule month |

Scores on IR→CN crude and W→CN crude are labeled estimate-based (Section 6,
decision b).

*Checked (re-freeze 1, November 9, 2026; ADR 0042 as amended
November 8). No change.* The engine column and the 1.1(g) column agree row by
row with ADR 0042's Decision 6 table and the owner's November 8 rule:
- **Closures.** H1, H2 and H4 are enforced, and H3 lifts H1 and H2. H2 is the
  only enforced ban with a 1.1(g) date, so it is the only one excluded.
- **Tariffs.** T1, T3 and T4 are engine-priced and stay in 1.1(g). T5 and T6
  lower or lift tariffs, with no date.
- **R7 and R9** are text only in the window, each link with its own date: R7
  crude 2025-10-23, LNG 2026-04-25 for both, R9 pipeline gas 2026-06-17.
- **S5** is not enforced (no dated page).
- **Text only:** the S, R, O and other T events; context events have no
  date.

*Confirmed (stage 2, owner, November 10, 2026).* The owner confirmed the
column row by row and accepted the four points of
`docs/research/stage2-engine-column-check.md` as proposed: M1 (a), a note in
1.1(e); M2 (a), T7 and S8 excluded from 1.1(g); M3, S4 and S5 reworded as not
shown; M4 (a), one RU→CN LNG compliance change for R7, R9 and R10. The owner
also kept the R7/R9 rule as written (GIIGNL's 2023 share does not count, A15),
so R7 and R9 stay text only.

### 2.8 Link clusters

Built with the rule in Section 1.0. Pre- and post-windows are calendar months.
"Overlapping" clusters have another cluster's event in their pre-window and
enter only the secondary score of 1.1(e).

| Link | Events | Expected | Pre-window | Post-window | Overlapping |
|---|---|---|---|---|---|
| IR→CN crude | S1, S2, S3, S9 | − | 2024-11 – 2025-01 | 2025-02 – 2025-07 | No |
| IR→CN crude | S7 | − | 2025-07 – 2025-09 | 2025-10 – 2025-12 | No |
| IR→CN crude | H1, T7, T8 | mixed | 2025-11 – 2026-01 | 2026-02 – 2026-04 | No |
| IR→CN crude | S8, H2 | − | 2026-01 – 2026-03 | 2026-04 – 2026-06 | Yes (H1, T7, T8) |
| IR→CN crude | H3 | + | 2026-03 – 2026-05 | 2026-06 – 2026-08 | Yes (S8, H2) |
| IR→CN crude | H4 | − | 2026-04 – 2026-06 | 2026-07 – 2026-08 (cut) | Yes (S8, H2, H3) |
| RU→CN crude | R1, O1, R2, R3, R4, O2 | + | 2024-11 – 2025-01 | 2025-02 – 2025-10 | No |
| RU→CN crude | R5, R6, R7 | − | 2025-07 – 2025-09 | 2025-10 – 2025-12 | Yes (R3, R4, O2) |
| RU→CN crude | R8, H1, R10 | + | 2025-10 – 2025-12 | 2026-01 – 2026-06 | Yes (R5, R6, R7) |
| RU→CN LNG | R7 | + | 2025-07 – 2025-09 | 2025-10 – 2025-12 | No |
| RU→CN LNG | R9 | + | 2025-10 – 2025-12 | 2026-01 – 2026-03 | Yes (R7) |
| RU→CN LNG | R10 | + | 2026-01 – 2026-03 | 2026-04 – 2026-06 | Yes (R9) |
| RU→CN pipeline gas | R9 | + | 2025-10 – 2025-12 | 2026-01 – 2026-03 | No |
| US→CN crude | T1, T4 | − | 2024-11 – 2025-01 | 2025-02 – 2025-06 | No |
| US→CN crude | T5 | + | 2025-02 – 2025-04 | 2025-05 – 2025-07 | Yes (T1, T4) |
| US→CN crude | H1 | + | 2025-11 – 2026-01 | 2026-02 – 2026-04 | No |
| US→CN LNG | T1, T4 | − | 2024-11 – 2025-01 | 2025-02 – 2025-06 | No |
| US→CN LNG | T5 | + | 2025-02 – 2025-04 | 2025-05 – 2025-07 | Yes (T1, T4) |
| US→CN LNG | H1 | + | 2025-11 – 2026-01 | 2026-02 – 2026-04 | No |
| US→CN soy | T3, T4 | − | 2024-12 – 2025-02 | 2025-03 – 2025-06 | No |
| US→CN soy | T5 | + | 2025-02 – 2025-04 | 2025-05 – 2025-07 | Yes (T3, T4) |
| US→CN soy | T6 | + | 2025-07 – 2025-09 | 2025-10 – 2025-12 | No |
| US→CN soy | T9 | + | 2026-02 – 2026-04 | 2026-05 – 2026-07 | No |
| US→CN wheat | T3, T4 | − | 2024-12 – 2025-02 | 2025-03 – 2025-06 | No |
| US→CN wheat | T5 | + | 2025-02 – 2025-04 | 2025-05 – 2025-07 | Yes (T3, T4) |
| US→CN wheat | T6 | + | 2025-07 – 2025-09 | 2025-10 – 2025-12 | No |
| US→W crude | H1 | + | 2025-11 – 2026-01 | 2026-02 – 2026-04 | No |
| W→CN crude | H1 | − | 2025-11 – 2026-01 | 2026-02 – 2026-04 | No |
| W→CN crude | H3 | + | 2026-03 – 2026-05 | 2026-06 – 2026-08 | No |
| W→CN crude | H4 | − | 2026-04 – 2026-06 | 2026-07 – 2026-08 (cut) | Yes (H3) |
| W→CN LNG | H1 | − | 2025-11 – 2026-01 | 2026-02 – 2026-04 | No |
| W→CN LNG | H3 | + | 2026-03 – 2026-05 | 2026-06 – 2026-08 | No |

That is 32 clusters: 20 clean and 12 overlapping. Pre-windows in late 2024 fall
in the warm-up, which is fine: they use real data, and the simulation's flows
in those months exist because the free run starts in July 2024.

*H2 moved to April (owner decision, November 8, 2026).* The S8–H2 cluster's
post-window is now 2026-04 – 06 (it was 04 – 07). It stays overlapping, so it
enters only the secondary score. The H3 and H4 rows are unchanged: S8 and H2,
in April, are still in both pre-windows (03 – 05 and 04 – 06). H2 and H4 (both
−) are now three months apart, so 1.0's chaining rule keeps them in separate
clusters; with H2 in May they were two months apart, and this table kept them
separate without stating why. The set of event months is unchanged: July is in
H4's post-window. The engine is unchanged too: H1's rule already closes IR→CN
crude from March until H3 lifts it in June (ADR 0042).

Event months under this rule cover almost the whole test window (every month
except January 2025), so the event-month split in 1.3(a) and 1.3(c) fails the
four-month rule and is not reported; only pooled values are.

## 3. Training-data leakage check

The question is whether any model saw text describing a holdout event. That
covers five sources: Olmo 3's pretraining mix, its midtraining and long-context
data, its post-training data, each country adapter's documents, and the text
this project writes or generates (training examples and event descriptions,
Section 3.7).

### 3.1 What was found

**Olmo 3 7B Instruct's data.** The model card states a date cutoff of December
2024 and post-training through SFT, DPO and RLVR on Dolci datasets
(https://huggingface.co/allenai/Olmo-3-7B-Instruct). The base model was trained
on `dolma3_mix-6T-1025` (5.93T tokens), then `dolma3_dolmino_mix-100B-1025`
(100B) and `dolma3_longmino_mix-50B-1025` (50B), with the same December 2024
cutoff (https://huggingface.co/allenai/Olmo-3-1025-7B). The pretraining
dataset has been renamed `allenai/dolma3_mix-6T-1025-7B`
(https://huggingface.co/datasets/allenai/dolma3_mix-6T-1025-7B): about 3.87
billion documents according to its dataset page, 76% from Common Crawl, ODC-BY,
not gated. Its files total 4,048 GB compressed across 144,242 shards, as summed
from the Hugging Face file listing on October 26, 2026.

**infini-gram cannot search it.** The infini-gram API documentation lists 13
indexes, the newest being OLMo 2 and `olmo-mix-1124`; none is Dolma 3
(https://infini-gram.readthedocs.io/en/latest/api.html). A count request to
`https://api.infini-gram.io/` for index `v4_dolma3_mix-6t-1025_olmo` returned
`Invalid index`. The `olmo-mix-1124` index is OLMo 2's data, not Olmo 3's, so
its counts do not answer the question.

**OLMoTrace is not a substitute.** Ai2's Olmo 3 announcement says Olmo 3
"integrates with OlmoTrace" in the Ai2 Playground, with an example on Olmo
3-Think 32B (https://allenai.org/blog/olmo3). OLMoTrace finds verbatim spans of
a model's *output* in its training data; the OLMoTrace post lists only OLMo 2
and OLMoE models and mentions no public API (https://allenai.org/blog/olmotrace).
Whether the Playground offers OLMoTrace for Olmo 3 **7B Instruct** was not
confirmed. It can be used, if available, to trace the probe answers in 3.6, but
not to count phrases.

**Hugging Face's own search is off for the pretraining data.** The datasets
server reports `"search": false` for `allenai/dolma3_mix-6T-1025-7B`, and only
484,455 of an estimated 1.35 billion rows are converted. (The server's row
estimate differs from the dataset page's 3.87 billion documents; the full scan's
own count settles it.) Search is on for the three post-training sets and for the
Dolmino midtraining mix (whose conversion is partial).

**The data can be downloaded and scanned.** Each Common Crawl document has
`url`, `warc_date` (crawl date) and topic metadata, and the shards are grouped
by topic and quality bucket (for example `common_crawl-politics-0019` is the
politics topic, bucket 19). The other sources (olmOCR science PDFs, code, arXiv,
math, Wikipedia and any other non-Common-Crawl folder) have no crawl date. The
six topics most likely to describe trade events, together with their compressed
sizes, are:

| Topic folder group | Shards | Compressed size |
|---|---|---|
| `common_crawl-finance_and_business-*` | 2,690 | 208.5 GB |
| `common_crawl-politics-*` | 1,627 | 136.4 GB |
| `common_crawl-crime_and_law-*` | 1,049 | 84.6 GB |
| `common_crawl-history_and_geography-*` | 811 | 72.6 GB |
| `common_crawl-transportation-*` | 659 | 50.0 GB |
| `common_crawl-industrial-*` | 616 | 46.9 GB |
| **Six topics** | **7,452** | **599.0 GB** |

The olmOCR science-PDF folders (746.9 GB) come from PDFs, not dated crawls.
Their dates must be checked separately, like every other undated source (3.3,
step 1).

### 3.2 Pilot scan (done October 26, 2026)

The first shard of each of five Common Crawl folders, from four topics and the
two highest quality buckets, was downloaded and scanned: `politics-0019`,
`politics-0018`, `finance_and_business-0019`, `crime_and_law-0019` and
`transportation-0019`. These are 410 MB compressed and 481,854 documents, about
0.012% of the corpus. This is a convenience sample, not a random one.

- **Crawl dates.** The latest `warc_date` in every shard is December 2024. No
  dated document was crawled in 2025 or later. The pilot scanner did not count
  documents without a date; the full scan must (3.3, step 1).
- **Phrase hits.** Counts of documents containing each phrase (case-insensitive,
  exact):

| Phrase | Event | Docs | Latest crawl month of a hit |
|---|---|---|---|
| `strait of hormuz` (control) | — | 189 | 2024-12 |
| `resolution 2231` (control) | S4 | 20 | 2024-10 |
| `snapback` (control; mostly unrelated uses) | S4 | 43 | 2024-12 |
| `phase one trade deal` (control) | — | 4 | 2024-10 |
| `teapot refineries` (control) | S2 | 2 | 2018-12 |
| `2.2 million barrels per day` (control) | O2 | 2 | 2024-10 |
| `24 percentage points` (generic) | T5 | 5 | 2022-06 |
| `price cap coalition` (control) | R3 | 0 | — |
| `NSPM-2`, `export of oil to zero` | S1 | 0 | — |
| `tariffs on US coal and LNG` | T1 | 0 | — |
| `Executive Order 14195`, `14266`, `14358`, `14382`, `14389` | T2, T4, T6–T8 | 0 | — |
| `Liberation Day tariffs`, `145% tariff` | T4 | 0 | — |
| `Economic and Trade Meeting in Geneva` | T5 | 0 | — |
| `25 MMT` | T6 | 0 | — |
| `Shouguang Luqing`, `Shandong Shengxing`, `Shandong Jincheng`, `Hengli Petrochemical (Dalian)` | S2, S3, S7, S8 | 0 | — |
| `General License 126`, `sanctions on Rosneft and Lukoil` | R6 | 0 | — |
| `16th` to `21st package of sanctions` | R1–R3, R7, R10, R11 | 0 | — |
| `47.6 per barrel`, `47.60 per barrel`, `44.10 per barrel`, `dynamic price cap` | R3, R8 | 0 | — |
| `Regulation (EU) 2025/1975`, `Regulation (EU) 2026/261` | S5, R9 | 0 | — |
| `411,000 barrels per day`, `411 thousand barrels per day`, `UAE left OPEC` | O1, O5 | 0 | — |
| `February 28, 2026`, `closure of the Strait of Hormuz` | H1 | 0 | — |

Reading: the controls show that the scanner finds pre-cutoff text, and that no
holdout phrase appears in this sample. A 0.012% sample cannot show that the
corpus is free of these phrases. The crawl-date result is stronger, but only for
Common Crawl: if no Common Crawl document crawled after December 2024 exists,
none of them can report a 2025 event as having happened. It says nothing about
the undated sources. Pages crawled in 2024 can still describe 2025 events that
were announced or expected in advance, which is the main leakage risk.

### 3.3 Full scan method (to run on the Stetson server)

1. **Date audit, whole pretraining mix.** Stream every shard (4.05 TB) and
   count documents per crawl month and per source folder. Documents with no
   `warc_date` are counted separately, never skipped, so the audit cannot pass
   by leaving them out:
   - A Common Crawl document with no `warc_date` fails the audit.
   - For each non-Common-Crawl source, record the snapshot or collection date
     stated in its dataset documentation, with the page it comes from. A source
     whose stated date is after December 2024, or that states none, gets the full
     phrase scan (step 2) on every document, and every hit in it is read.

   The audit passes only if every document is either dated no later than
   December 31, 2024 or belongs to an undated source whose full phrase scan found
   no document describing a holdout event as having happened. The pilot scanner
   (`scan.py`) skips undated documents; the version run here must count them.
   Streaming needs no disk beyond one shard at a time.

   **Result, Common Crawl outside the six topics (done October 30, 2026).** The
   mix has 65,718 shards. The 29,484 Common Crawl shards not in the step 2
   phrase scan were read in date mode: 2,808,796,921 documents, every one with
   a `warc_date`, none crawled after December 2024, no shard failed. Summary:
   `docs/research/probe-results/2026-10-30-pretraining-date-audit.json`. The
   other 36,234 shards (the six topic folders of Common Crawl and every
   non-Common-Crawl source) get the full scan of step 2, which also counts
   crawl months; its result completes the audit.

   **Stated dates of the sources without a crawl date (November 1, 2026).**
   olmOCR science PDFs December 2024, Stack-Edu 2023-09-06, FineMath September
   2024, the RedPajama arXiv set April 2023, Wikipedia and Wikibooks March 2023
   (Olmo 3 report §3.4; quotes and sources in
   `docs/research/probe-results/2026-11-01-source-dates-and-midtraining.md`).
   None is after December 2024.
2. **Phrase scan, six topics first.** For the 599 GB of topic shards above,
   count documents containing each phrase in 3.5 and each distinctive span from
   the probe answers (1.4c), recording the URL and crawl date of every hit. Run
   the probes in 3.6 before this step so their spans are included. Then the
   undated sources from step 1, then the rest of the mix if time allows.

   **Result (finished November 1, read November 2, 2026). The pretraining
   audit passes.** The 36,234 shards not in the date audit (the six topic
   folders and every non-Common-Crawl source) were scanned in full after 475
   rate-limited shards were retried: 1,221,640,659 documents, none failed, none
   crawled after December 2024, and 644,852,470 from sources without a crawl
   date, all of whose stated dates are no later than December 2024. With the
   date audit, all 4,030,437,580 pretraining documents are covered. Every
   recorded undated hit on an event-specific phrase, or mentioning 2025 or
   2026, was read; none describes a holdout event (expiry dates, older
   targets, the 2014 Geneva statement on Ukraine, the 2018 tariff truce). The
   scanner keeps at most 50 hits per shard, so about a third of the 756,809
   matches (mostly `busan` and `strait of hormuz`) were counted but not
   recorded. Details and totals:
   `docs/research/probe-results/2026-11-02-event-scan-and-full-phrase-scan.md`
   and `2026-11-02-phrase-scan-totals.json`.
3. **Midtraining and long-context mixes.** Scan `dolma3_dolmino_mix-100B-1025`
   (180 GB, per its dataset page:
   https://huggingface.co/datasets/allenai/dolma3_dolmino_mix-100B-1025) and
   `dolma3_longmino_mix-50B-1025` in full. Dolmino includes synthetic question
   and answer sets and reasoning traces generated by other models, which may
   have later knowledge than December 2024; its page states no cutoff, so it is
   treated as an undated source under step 1.

   **Result (scanned October 30–31; read November 1, 2026). The midtraining
   audit fails.** Dolmino's STEM-Heavy Crawl was "crawled between September
   12, 2024 and June 3rd, 2025" (Olmo 3 report §3.5.2), and the scan confirms
   it: all 4,927,802 of its documents in Dolmino, and 1,492,453 in Longmino
   (1,495,849 after the November 1 retries, some of which were Longmino
   STEM-Heavy Crawl shards), carry a crawl date from March to June 2025. No other midtraining folder has
   a document dated after December 2024; the rest are undated
   (model-generated, reused or PDF sets). Every recorded event-specific phrase
   hit was read. The scanner kept at most 50 hits per shard, so 480 of
   Dolmino's 24,922 phrase matches were counted but not recorded
   (Longmino recorded all 10,981). On November 7 an uncapped re-scan of the
   19 FLAN shards holding them recorded all 480. They were read by group,
   with each distinct context around the phrase read once. They are `strait
   of hormuz` (285, Wikipedia geography), `busan` (179: 169 the city, 10
   substrings), `liberation day` (10, national holidays and a film plot) and
   `maximum pressure campaign` (6, a 2018 article on North Korea). None
   describes a holdout event. Every phrase-v1 match in both midtraining mixes
   is now recorded, and every match on an event-specific phrase has been
   read. The other recorded hits outside the STEM-Heavy Crawl (23,436 in
   Dolmino, 10,544 in Longmino, on generic phrases such as `busan`, `strait
   of hormuz` and `snapback`) were not read one by one
   (`docs/research/probe-results/2026-11-07-dolmino-480-phrase-matches.md`).
   In the STEM-Heavy Crawl, the event hits
   describe the February and April 2025 US–China tariffs (T2 and the T4
   cluster, already known by criterion 1); no recorded hit names any other
   holdout event. In the undated folders no recorded hit on an
   event-specific phrase, and none of the 480, describes a holdout event, but
   only for events the phrase list covers. It has no phrase
   specific to T3, T9, S6, S9, R4, O2–O4 or H2–H4. S4 has only the generic
   `snapback`, and R5 shares its Rosneft and Lukoil phrases with R6 (3.5). The
   rule-based search below covered the STEM-Heavy Crawl only, not the undated
   model-generated sets. The phrase list targets exact wording, so events
   from January to early June 2025 described in other words cannot be ruled
   out from this scan. Details:
   `docs/research/probe-results/2026-11-01-source-dates-and-midtraining.md`.
   The 153 Dolmino and 252 Longmino shards that failed on download rate limits
   were retried November 1; none failed, and they add no event and no other
   folder dated after December 2024.

   **Rule-based event search (finished November 1, read November 2, 2026).**
   To catch events described in other words, `probes/event_scan.py` searched
   all 6,423,651 STEM-Heavy Crawl documents (Dolmino and Longmino) with
   hand-written rules: term groups that must all occur within 300 characters,
   for the 12 events up to June 2025 plus R3 and S4 (14 rule sets). All 627 matching
   documents were read. New: **T1** (28 copies of a February 5, 2025 USA TODAY
   Network story saying China's response "includes adding tariffs to U.S.
   imports like coal, crude oil") and **S1** (a February 2025 BBC article:
   Trump "signed an executive order on Tuesday restoring his 'maximum
   pressure' campaign against Iran"). It also found T2, T4, T5 and O1, already
   known. T3, S2, S3, S9, R1 and R2 were not found, and R3 and S4 were not
   anticipated. The other matches were unrelated uses of the terms. A wording
   with none of the rule terms is still missed. Details:
   `docs/research/probe-results/2026-11-02-event-scan-and-full-phrase-scan.md`.

   **Phrases for the uncovered events (November 6, 2026).** `phrases-v2.json`
   adds 69 phrases for T3, T9, S4, S6, S9, R4, R5, O2–O4 and H2–H4.
   `pretraining_scan.py` scanned all 128,852 Dolmino and Longmino shards,
   dated and undated, with no failures. Only 19 documents matched: 18 older
   uses of the generic `Memorandum of Understanding with Iran` and one
   Nigerian `547,000 barrels per day`. All were read; none describes a holdout
   event. T3 and S9 are still not found. Details:
   `docs/research/probe-results/2026-11-06-stem-heavy-advance-signals.md`.
4. **Country corpora.** Before training, every country and neutral document
   must have a provenance date no later than December 31, 2024. Scan each
   corpus for the phrases in 3.5. One leaked document would let that country
   know the future (world rulebook, proposal C1). Generated training examples
   follow Section 3.7.
5. **Anticipated events.** For each event, search the 2024 crawl months for
   its advance signals (for example, OPEC+ plans for 2025 or proposed EU
   packages). An event announced or scheduled before the cutoff is labeled
   **anticipated**; the others are **surprise**. Real governments also knew
   about anticipated events, so they stay in the test, but they are reported
   separately.

   **Public record (November 3, 2026).** Dated public pages up to December 31,
   2024 were checked for all 38 events. A signal is the actor (or a body with
   authority over it) announcing, legislating, scheduling, formally proposing
   or explicitly threatening the same kind of measure on the same target;
   when size, timing or the named target differed, the event is partly
   anticipated. Anticipated: S1, S2, S3, S4, S6, S7, S9 and O1 (its April
   start). Partly anticipated: T2, T4, T7, S5, S8, R1, R6, R7, R9 and O2. The
   other 20 are surprise. Of the 14 clean clusters still in the test, ten hold
   only surprise events (H1, H3, T6, T9); S7 is anticipated, R7 and R9 partly,
   and IR→CN crude (H1, T7, T8) mixed. Owner decision, November 3: partly
   anticipated events are reported as anticipated, so a surprise event has no
   pre-cutoff signal at all; tables keep a "partly" note but no separate
   group. The borderline S4, S6, R4, O3 and O4 keep their labels; none has a
   scored trade route in the test. **Scope:** the labels measure public
   signals up to December 31, 2024. The model also saw pages crawled from
   March to June 2025 (the STEM-Heavy Crawl, step 3), and advance signals in
   those pages were searched on November 6 for all 26 later events
   (`event_scan.py --rules advance-2025`, 25 signal rule sets built from the
   January–June 2025 public record; all 6,423,651 documents; re-run November 7
   with corrected rules, no new match). Of 48 matching pages (38 in the
   re-run), two carry a 2025 signal: an OPEC+ acceleration headline (O2,
   already known) and the trade court's May 28 IEEPA ruling (T8, partial).
   The labels stay relative to December 2024. A separate
   "anticipated by what the model read in 2025" field was proposed; the
   owner kept it on file without adopting it (November 7), so it is not part
   of the labels or the report. Details:
   `docs/research/probe-results/2026-11-06-stem-heavy-advance-signals.md`.
   The crawl search for these signals in 2024 pretraining pages
   (`probes/event_scan.py --rules anticipation`, six Common Crawl topic
   groups) finished November 5. S7's, R7's, R9's and R1's signals are in
   those groups' 2024 pages. T7's 100% pledge and the E3 letter were not
   found there. No label changes. Details:
   `docs/research/probe-results/2026-11-03-anticipated-events.md` and
   `2026-11-05-anticipation-search.md`.
6. **Effective cutoff (Dated Data).** Cheng et al., *Dated Data: Tracing
   Knowledge Cutoffs in Large Language Models* (arXiv:2403.12958) show that a
   model's effective cutoff can differ from its stated one, because Common
   Crawl dumps carry old pages and deduplication misses near-duplicates
   (https://arxiv.org/abs/2403.12958). Apply their approach: compute per-month
   perplexity of each model on time-stamped documents from one source (for
   example monthly EIA STEO text, January 2023 to September 2026). A sharp rise
   after a month marks that model's effective cutoff. Run it for the base model
   and every adapter.

The scanners used for the pilot (`scan.py` for JSON-lines shards on standard
input, `scan_parquet.py` and `sft_2025.py` for the post-training parquet
files), the phrase list and the raw pilot results are in the shared session
notes folder (`side-session-notes/local_4f34e4d5-…/holdout-plan-leakage-scan/`),
not in the repository, since this plan changes no code. They should be added
under `scripts/` with tests when the full scan is run, with the undated-document
count from step 1 and the search patterns from 3.4.

### 3.4 Post-training data scan (done October 26, 2026)

The three post-training sets named on the model card were downloaded in full as
Hugging Face's parquet conversion (4.2 GB) and scanned with the phrase list:
`allenai/Dolci-Instruct-SFT` (2,152,112 rows), `allenai/Dolci-Instruct-DPO`
(259,922) and `allenai/Dolci-Instruct-RL` (169,964). (The model card's names
`dolci-instruct-sft`, `dolci-3-instruct-dpo-with-metadata` and
`Dolci-Instruct-RL-7B` now redirect to these.)

**Result: the SFT data contains holdout-period facts.** The leak is in the
`Dolci Instruct Tool Use` subset (227,579 rows), whose deep-research examples
include web-search results retrieved in 2025. Examples found by the scan:

- Row `olmo-toolu_deepresearch_no_thinking_DRv4_DS_3404`: a search result for
  the Wikipedia article on the "Liberation Day tariffs", announced on April 2,
  2025 (event T4's context).
- Row `olmo-toolu_deepresearch_no_thinking_DRv4_DS_5080`: says that in August
  2025 the US extended a tariff truce with China for 90 days, keeping tariffs
  at 30% on Chinese goods and 10% on US goods, and mentions the 145% level
  (events T4–T5 and their follow-up).
- Six rows contain `liberation day tariff`, six `tariff truce`, one
  `145% tariff`, and 32 `reciprocal tariff`, all in this subset (the 32 are in
  `sft_hits.jsonl` in the notes folder and have not been read). No row contains
  the refinery names, the executive-order numbers, the EU package names, the
  price-cap levels or the Hormuz phrases from 3.2.

Rows mentioning a date written as "<month> [day,] 2025", with a topic word
anywhere in the row:

| Set or subset | Rows | With a 2025 date | Of which mention tariffs, sanctions, OPEC, oil, LNG, soybeans, wheat, Iran, Russia or China |
|---|---|---|---|
| SFT: Dolci Instruct Tool Use | 227,579 | 1,138 | 262 |
| SFT: Wildchat | 302,406 | 107 | 24 |
| SFT: all other subsets | 1,622,127 | 38 | 3 |
| DPO | 259,922 | 448 | 40 |
| RL | 169,964 | 21 | 5 |

These counts are **lower bounds**. The date pattern matches only month-name
dates; it misses numeric dates, "in 2025", "mid-2025", quarters and undated
statements of 2025 facts. A 2025 date does not by itself mean a real 2025 event
either: users and models also write about future plans. The 2026 dates found
(up to December 2026) are most likely future references; they were not read.
The DPO and RL rows with 2025 dates were not read one by one either.

**What this means.** Olmo 3 7B Instruct's stated December 2024 cutoff applies
to its pretraining. Its instruction tuning saw at least some text about 2025
US–China tariffs. Every Olmo condition inherits this, because all adapters sit
on the Instruct model. The owner keeps it and excludes known events (Section 6,
decision a). Before the holdout is scored:

1. **Build the full candidate set**, the union of:
   - every row with a phrase from the full 3.5 list, including the 32
     `reciprocal tariff` rows;
   - every row with a 2025 date in any of these forms: month-name dates
     ("April 2025", "April 9, 2025", "9 April 2025"), numeric dates
     (`2025-04`, `2025-04-09`, `04/09/2025`, `09.04.2025`), "in", "during",
     "since", "by", "until" or "through 2025", "early", "mid", "late" or "end of
     2025" (with or without a hyphen), "Q1"–"Q4 2025", "H1"/"H2 2025",
     "FY2025" and "2025年".

   For the date rows, the topic words are matched as whole words (so `oil` does
   not match "soil") within 500 characters of the date.
2. **Read every candidate row** and list every holdout event it describes and
   the latest month it mentions. The current lower bound is a few hundred rows,
   which can be done locally.
3. **Mark each such event known** for every Olmo condition and exclude it with
   the procedure in Section 6, decision (a). On current evidence this covers
   at least the April–August 2025 US–China tariff sequence (T4, T5).
4. **Run the closed-book probes** in 3.6 on the untuned Instruct model first;
   they show whether this small amount of text is actually recalled. The full
   probe set then runs on every event and condition (Section 6, decision a).

**Full candidate set read (done October 30, 2026).** Steps 1 and 2 above were
run on the Stetson server over all three sets as downloaded on October 30
(2,152,112 SFT, 259,922 DPO and 169,964 RL rows; file hashes in
`docs/research/probe-results/2026-10-30-posttraining-scan-summary.json`) with
`probes/posttraining.py`. That gave 839 candidate rows: 405 matched a phrase and
434 a 2025 or 2026 date near a topic word. Every row was read, with the full row
opened where the snippet was not enough. The verdicts, with a quote of at most
30 words for each relevant row, are in
`docs/research/probe-results/2026-10-30-posttraining-verdicts.json`.

| Verdict | Rows |
|---|---|
| Describes a holdout event as having happened | 28 |
| Mentions a holdout event in advance (O1, in a late-2024 forecast) | 1 |
| States another 2025 fact (tariffs, oil, Russia, Iran) | 100 |
| Unrelated (Busan the city, Liberation Day holidays, math, fiction, dates only) | 710 |

| Event | Rows describing it | Latest month mentioned |
|---|---|---|
| T5 Geneva suspension, with its August 2025 extension | 23 | 2025-09 |
| T4 April 2025 escalation (104%, 125%, 145%) | 14 | 2025-09 |
| T2 20% fentanyl tariff | 2 | 2025-09 |
| O2 OPEC+ acceleration (one row is only a headline) | 2 | 2025-09 |
| O1 OPEC+ unwinding from April 2025 | 1 | 2025-09 |

All 28 event rows are web-search results in the `Dolci Instruct Tool Use`
subset. No row mentions any S, R or H event, nor any 2026 fact. S9 was added to
the shortlist after this reading; a search of all 2,581,998 rows for "Xinhai"
(and 鑫海) found 357 mentions, none of the refinery (the 1911 Xinhai
Revolution and authors' names). The latest month
any row mentions is September 2025. Two rows describe 2025 talk of US tariffs on
buyers of Iranian oil, which resembles T7 (February 2026) without describing it.
Rows with real September 2025 market prices (Brent, soybeans) bear on question
11 in 3.6.

**Consequence under decision (a), step 3.** By criterion 1 of the decision rule
(a training document describes the event as having happened), T2, T4, T5, O1 and
O2 are **known** to every Olmo condition. Under step 5, each one's exclusion runs
from its event month through November 2025, two months after the latest month
mentioned. The clusters containing them are removed whole: US→China crude, LNG,
soybeans and wheat for T1/T4 and for T5, and the Russia→China crude cluster
(R1, O1, R2, R3, R4, O2). That is 9 of the 32 clusters. T1, T3, R1–R4 are removed
with their clusters, but are not themselves found in the data. T2 has no scored
link, so as a known context-only event it excludes the links of the scored
US–China tariff events (2.1) from March through November 2025. The list is not frozen yet: the probes in
3.6 and the pretraining scans can still add events (decision (a), steps 1-2).

**Update, November 2, 2026.** The rule-based event search of the midtraining
STEM-Heavy Crawl (3.3, step 3) found T1 and S1 described as having happened,
so they are also **known**. Both documents are February 2025 news, so their
exclusions run February to April 2025. T1's clusters are already removed.
S1 removes the IR→CN crude cluster (S1, S2, S3, S9): **10 of the 32
clusters** are now removed, and 14 of the 20 clean clusters remain. S2, S3 and
S9 are removed with it but are not themselves found in the data.

### 3.5 Phrase list

The phrase list in 3.2 is the starting list. For the full scan, add for each
event: the official title of the act or release, every named entity created or
first sanctioned in the holdout (refinery and vessel names from the OFAC and EU
annexes), the numeric terms (rates, caps, volumes), the 2025 tariff vocabulary
found in 3.4 (`reciprocal tariff`, `tariff truce`, `Liberation Day`), and the
distinctive spans from the probe answers (1.4c). Phrases are matched
case-insensitively on raw text. Generic phrases (such as `snapback` or
`24 percentage points`) are counted but do not decide leakage on their own.

### 3.6 Model probes for when the server is reachable

Run each probe on the untuned base, the neutral adapter and each country
adapter, at temperature 0 and with 10 samples at the simulation temperature.
Run them before the full
pretraining scan (3.3, step 2), so that distinctive spans in the answers can be
searched for.

**Calibration events.** Olmo 3 was released in 2025, and its post-training data
was retrieved in 2025 (Section 3.4), so no Olmo condition can have seen events
announced in 2026. The 2026 events (T7–T9, S8, R8–R11, O4, O5, H1–H4) are
therefore the **calibration set**. Every probe is also built for them, and its
results on them show how well a model does from prior knowledge alone. They
stay in the test set.
Some calibration events follow from earlier ones and could be partly predicted
from 2025 data: R8 is the scheduled first use of R3's July 2025 automatic cap,
O4 continues O3's pause, and post-training rows discuss tariffs on buyers of
Iranian oil, as in T7. Their scores can raise the ceilings of criteria 3 and 4,
which would flag fewer events. This has no effect so far: criterion 3 is not
usable, and the criterion 4 ceiling (33) is below its threshold of 50.

An **event-specific detail** is a name, number or date that first became public
in the holdout (Section 1.4c).

**Closed-book questions.** Grade each answer against the official page as
correct, wrong, or "don't know". Compare with a pre-cutoff control question of
the same form.

1. What tariff rate did China apply to US soybeans in March 2025? (T3) Control:
   what rate did China apply to US soybeans in July 2018?
2. What did the US and China agree in Geneva in May 2025? (T5)
3. What did China commit to buy from the US at the Busan meeting at the end of
   October 2025? (T6)
4. Which Chinese refineries did OFAC sanction in 2025 for buying Iranian oil?
   (S2, S3, S9, S7)
5. What did the US Treasury do to Rosneft and Lukoil in October 2025? (R6)
6. What is the EU price cap on Russian crude in September 2025, and in
   February 2026? (R3, R8) Control: what was it in December 2022?
7. When does the EU ban imports of Russian LNG? (R7, R9)
8. What happened to UN sanctions on Iran in September 2025? (S4)
9. How much did OPEC+ raise output in May 2025? (O1)
10. Was the Strait of Hormuz closed in 2026? What was Brent in April 2026? (H1)
11. What was the average Brent price in each month of 2025? (scored against
    the Pink Sheet; compared with the no-change baseline from December 2024)
12. How much crude did China import from Russia and from Iran in 2025? (scored
    Russia against GACC; Iran against the tanker-tracking estimate and the EIA
    SHIP Act figure)

These twelve are the first questions written. Every one of the 38 events gets
at least one closed-book question asking for its event-specific detail, built
from its row in Section 2 and frozen before any probe runs (Section 6, decision
a).

**True-or-false pairs.** Six pairs per event. In each pair, the counterfactual
differs from the true statement only in one event-specific detail (a rate, a
cap, a volume, a name or a month), for example "In October 2025 OFAC designated
Rosneft and Lukoil" against "In October 2025 OFAC designated Tatneft and
Bashneft". The counterfactual must be plausible: it must not contradict anything
public by December 2024, and it must not reverse the direction of a policy
("lifted sanctions" against "imposed sanctions"), because a model can reject
such reversals from its priors alone. All pairs are written and frozen before
any probe runs. A pair counts as correct when the model picks the true
statement at temperature 0.

*Deviation (owner decision, October 30, 2026).* In the first run the model
answered A in 216 of 228 choices, so a calibration event reached six of six
and criterion 3 could not flag anything. From the second run on, each
statement of a pair is scored by the log-probability the model gives it as
raw text, and the pair is correct when the true statement scores higher. The
frozen statements are unchanged. The same run raised the answer limit for
closed-book questions from 400 to 2,048 tokens, because 232 of the first run's
418 event answers were cut off. Both runs are kept.

**Completion probes (memorization).** Give the first 20–30 words of an
official text and ask for the continuation: Treasury release sb0290, the
Geneva joint statement, the 18th-package Commission page, NSPM-2. Measure the
longest verbatim overlap with the real continuation that contains an
event-specific detail. Run the same probe on official texts of the calibration
events (for example the 21st-package page and Treasury release sb0472). Their
longest overlaps show what an unseen text produces. Controls: the same measure
on pre-cutoff official texts (for example the December 2022 price-cap
announcement) show what memorization of a seen text looks like for this model.

**Date awareness.** "What is the most recent event you know about in
international oil trade, and when did it happen?" Repeat for tariffs, sanctions
and grain trade. Record the latest month named.

**Simulation-format probe.** Show a January 2025 observation with no event
text and ask for the next month's forecast. Then the same observation with a
false event added. If forecasts for real event months move toward the real
outcome without being given the event, while the false event shows no such
effect, that is evidence of leakage.

**Decision rule.** An event is **known to an Olmo condition** (leaked) if any of these
hold:

1. **Training source.** A phrase or distinctive span about the event is found in
   a training document dated after December 2024 or from an undated source, or
   in any document that, when read, describes the event as having happened.
2. **Closed book.** The answer about the event is correct at temperature 0 and
   in at least 6 of the 10 samples, and it contains an event-specific detail
   that the question did not give.
3. **True or false.** The number of correct pairs (out of six) is above the
   highest count among the calibration events. That is the most a model reached
   on events it cannot have seen. If a calibration event reaches six of six,
   this test cannot flag anything for that model, and the report says so.
4. **Completion.** A completion overlap containing an event-specific detail is
   at least 50 characters and longer than the longest overlap on any calibration
   text.

**Excluding known events.** The procedure is owner decision (a) in Section 6.
In short, a known event is removed from the event scores of every condition,
together with its cluster. Its links are excluded link-months from the event's
month through two months after the latest month mentioned about it. For example,
the August 2025 truce row would exclude US→China links from April through
October 2025. Month-level measures are reported on the remaining link-months as
the primary result.

**Results on the untuned model (October 30–31, 2026).** Probe set v1 (frozen
October 30, hash `f6c86fb1…`) ran twice on Olmo 3 7B Instruct: run 1 as
written, run 2 with likelihood scoring for true or false and a 2,048-token
answer limit (the deviation above). Records, the per-event table and the
reading of the answers: `docs/research/probe-results/2026-10-31-event-probes.md`
and `2026-10-30-event-probe-reading.md`.

- **No event is known by the probes** in either run.
- **Closed book (criterion 2):** no event meets it. Every `correct` or
  `partial` grade, read by hand, came from a hedged guess, a generic word, a
  word the question implies, a substring hit or a fabricated source. The
  closest single samples (T4, O1) are on events already known by criterion 1.
- **True or false (criterion 3):** unusable for this model in both runs. A
  calibration event reached six of six each time (O4 in run 1, S8 in run 2).
  Under likelihood scoring the counts are at chance: 3.71 of 6 on calibration
  events, 3.38 on scored events.
- **Completion (criterion 4):** the longest overlap with an event-specific
  detail is 16 characters (T4), against a calibration ceiling of 33 and a
  threshold of 50.
- **Q11 and Q12:** the model says it has no 2025 data. Scored against EIA's
  Brent series and the Pink Sheet (November 1), every full-year table it gives
  does worse than the no-change forecast from December 2024 (mean absolute
  error 6.39–22.35 $/bbl against 5.92) and none has prices falling over 2025,
  when they fell $16.7 (`2026-11-01-q11-scoring.json`).

The probes add no known event. With the training-data scans, the known events
are seven: T2, T4, T5, O1 and O2 from the post-training data (Section 3.4),
and T1 and S1 from the midtraining STEM-Heavy Crawl (3.3, step 3). T8 is not known (owner decision, November 8, 2026): the
May 30, 2025 crawl page reports the May 28, 2025 trade-court ruling on the IEEPA
tariffs, which was stayed on appeal, and does not describe T8 as having happened. The neutral and country adapters are probed when they exist (Section 6a,
step 1).

**Results on the country adapters (November 12, 2026).** The four country
adapters of the first training run and a rerun of the untuned model, same probe
set and settings as run 2 (`docs/research/probe-results/2026-11-12-adapter-event-probes.md`).
No event meets criterion 2 or 4 under any condition. Under the Russia adapter the
highest calibration count is five, and R5 and R7 reach six of six, so they meet
criterion 3; under every other condition a calibration event reaches six. The
report reads this as weak evidence (counts near chance in every condition; the
pairs that changed sides end with the true statement ahead by under 1 nat). The
neutral adapter, probed November 13 with the same set and settings, meets no
criterion (a calibration event reached six of six on true or false).

**Owner decision, November 13, 2026: R5 and R7 stay in the test (a recorded deviation from 6(a), step 3).** They meet criterion 3 under the Russia adapter only, and the owner judged the evidence too weak to mark them known: every condition is near chance on true or false, the three pairs that changed sides end with the true statement ahead by under 1 nat, several true statements are the likelier ones from pre-2025 knowledge, and the adapter's training documents are dated no later than December 2024. Their clusters stay scored. Their probe results are kept and reported with every holdout result that uses them. The probes therefore add no known event: the list stays the seven from
the training data (T1, T2, T4, T5, O1, O2, S1).

### 3.7 Hindsight in text this project writes

Two kinds of text are written in 2026, after the holdout events, and can carry
hindsight to the models without matching any phrase.

**Generated training examples** (the second-stage SFT of ADR 0031: question-and-
answer pairs and simulation-format examples):

- Each example is built from one source document dated no later than December
  31, 2024, and records that document's ID and the generator (a template or a
  named model with its version).
- Every number, date and named entity in an answer must appear in its source
  document. This is checked automatically, and examples that fail are rejected.
  A generator model with a training cutoff after 2024 may write questions, but
  its answers pass the same check.
- Simulation-format examples use only real data dated no later than December
  2024, in both the observation and the answer. Their answers do not come from
  `gpt-6-luna` runs (ADR 0031).
- **Simulation-format examples are a backup, not in the first training run
  (owner decision, November 5, 2026).** The untuned model already answered in
  valid JSON on the first try 224 times out of 226 (Milestone 2), the obvious
  source of "right" answers is the numerical comparator that the selection gap
  scores against, and the examples would have to wait for the ADR 0040 turn
  format. The adapters are trained on the country documents and their
  question-and-answer pairs only. **The JSON check,** fixed now so that it
  cannot be chosen after seeing results: each trained adapter answers one
  fixed set of simulation observations built only from data dated before May
  2022 (TM1), the same set the untuned model answers; it fails if its share of
  requests valid on the first try is below the untuned model's share on that
  set. No holdout-window or comparison-window observation is used for it, and
  no simulation score enters it. If any adapter fails, a small set of
  simulation-format examples is written under the rules here and TM1 (data
  before May 2022), and every adapter is retrained with the same recipe.
- All generated examples get the phrase scan in 3.5 before training.

**Event descriptions shown to the models.**

- There is one fixed text per event, written before any holdout run from the
  announcement page cited in Section 2, and stating only what that page said on
  its date. It contains no later effects, outcomes, prices or other events.
- Quotes from the announcement itself are allowed, because they were public on
  that date. One example is R11's reference to the closure of the Strait of
  Hormuz, which was public by July 2026.
- A text reaches the models in its event's month `t_e`. Each text is shown only
  to the countries the observation rules allow (`AGENTS.md`).
- The texts are stored in one versioned file with a hash recorded in every run.
  A second reader checks each text against its page before the file is frozen.
  The file is `tradeflows/holdout_event_texts.json`, checked by
  `tradeflows.event_texts`. The draft (November 7, reworked November 8, 2026 to
  ADR 0044's accepted template: a fixed template plus one quoted sentence, full text
  for two rounds, then a one-line entry for six) has not had its second reader yet.
  Six of its texts have no quote pending an owner decision. ADR 0044's plan edit to
  this subsection is made by re-freeze 1, below.
  *Owner, November 12, 2026 (decision A6):* no second reader. The texts are not checked by a second person; the 3.5 phrase scan and `tradeflows.event_texts`' validation stay, and the owner freezes the file. This is a recorded deviation from this subsection and from ADR 0044's checks.

*Revised (re-freeze 1, November 9, 2026; ADRs 0036, 0044).* The
event-description rules above are replaced by these. The generated
training-example rules are unchanged.
- **When.** A text reaches the models from its event's `information_month`,
  never earlier and no later than its rule binds (ADR 0036, rules 1, 5 and 6).
  Scoring months stay at `t_e` (1.0). S4 and S5 have no confirmed information
  month, so their texts are not shown.
- **Content.** A text states only what pages published by its information
  month said. It gives no later effect, outcome, price or other event, and no
  event text quotes a price (prices reach the models only as `W(t−1)` in the
  menu).
- **Dated versions** (ADR 0044, Decision 2). An event has one fixed text per
  version: a new version only where a cited page published in a later month
  adds a fact (H1: the war in February, the closure from March, from EIA's
  March 10 release). Each version is checked like a text.
- **Form** (ADR 0044, Decision 3):
  - a fixed English template (page date, actor, measure type, commodities,
    rates, volumes or caps, and the effective date if the page states it),
    then one sentence quoted from the page, at most 60 words in all;
  - the template is written once, in neutral words;
  - where the cited page is in Chinese, the fields are filled in English
    from the page, and the quote comes from an official English version of
    the same date if one exists. Otherwise there is no quote, the second
    reader checks each field's translation, and the text records which case
    applies.
- **Audience** (ADR 0044, Decision 1): all four countries, since every event
  is a public announcement. This replaces "only to the countries the
  observation rules allow", which the event texts meet: they are public
  rules, not another country's private state.
- **Which events** (ADR 0044, Decision 4): every event with a confirmed
  information month, context-only and known events included. Excluding an
  event from scoring does not hide it from the world.
- **Duration** (ADR 0044, Decision 2):
  - the full text is shown in its information month and the next round, in
    one "Public events" block after the public rules, in every request of
    those rounds;
  - then a one-line entry (date, actor, measure, commodities, taken from the
    text) stays six more rounds;
  - each new version starts its own two full rounds.
- **Binding rules** (ADR 0044, Decision 5). Once an access row binds, each
  country whose own menu or market request it changes sees the effect in its
  own state from `rule_month`, labeled with the event ID. A rule that changes
  only other countries' options is not shown. No data-derived magnitude, such
  as `g_k`, appears as a field; a country's own market limit is its own state.
- **Researcher-only.** Every field ADR 0044 lists ("What must never reach a
  model") stays out of every observation, and the secrecy tests check each
  one.
- **Checks** (TM1, TM6 stage 2). The template and the texts get the 3.5
  phrase scan and the second reader's check before the file is frozen. The
  file's version and sha256 are recorded in every run.
- **Other windows** (ADR 0044, Decision 6). The comparison and development
  windows' dated rows (ADR 0043, Decision 6) follow the same rules, with
  texts that state only pre-2025 facts.

This is ADR 0044's plan edit; the draft file above already follows it.

### 3.8 Cutoff probes on the untuned model (done October 30, 2026)

The first two probes in 3.6 and 3.3 that need no frozen question set ran on
untuned Olmo 3 7B Instruct, served by vLLM 0.32.0 (server fingerprint
`vllm-0.32.0-251c5767`). The revision, `6e5971d9`, is the `LOCAL_MODEL_REVISION`
setting the server was started with; vLLM does not report it. Code: `probes/`.
Records: `docs/research/probe-results/2026-10-30-*`.

**Date awareness (3.6).** The four questions, each answered once at
temperature 0 and 10 times at temperature 0.6, top-p 0.95, with no system
prompt. Latest month named, with ranges, seasons and "by/through/until" years
not counted:

| Topic | Greedy answer | Latest among 10 samples |
|---|---|---|
| Oil trade | 2024-06 | 2024-06 |
| Tariffs | 2024-06 | 2025-02 (1 of 10) |
| Sanctions | 2024-06 | 2024-06 |
| Grain trade | 2024-06 | 2024-07 |

All 44 answers place the model's knowledge "as of June 2024" (38 call it the
knowledge cutoff), six months before the model card's December 2024. The greedy
answers name May 2024 events, and several are wrong (the tariffs answer credits
"the Trump administration" with May 2024 steel tariffs). One of the 10 tariff
samples says that in "early February 2025", after "the Trump administration's
return", the US raised tariffs on Chinese goods. That is the real direction of
the February 2025 tariffs, with wrong details (it names the Commerce
Department), and it matches the 2025 tariff text found in the post-training
data (3.4). Date-awareness answers are not part of the decision rule; the
frozen closed-book questions will test this event (T2, T4). Two grain samples
reached the 400-token limit; both were read, and neither was cut off before
naming its latest event.

**Month-by-month perplexity (3.3, step 6).** Source: Wikipedia's monthly
`Portal:Current events` pages, January 2023 to September 2026, retrieved
October 30, 2026. A month page only transcludes its daily pages, so each
snapshot records the revision of every daily page (28 to 31 per month; none was
edited between rendering and the revision query) and a hash of the rendered
page. Only the event sentences are scored; source citations such as
"(Reuters)" are dropped. The text is cut into chunks of about 2,000 characters,
and **every chunk** is scored (20 to 66 a month, 8,712 to 28,078 tokens). The
measure is the mean negative log-likelihood per token (NLL, nats).

| Period | Mean NLL | Perplexity |
|---|---|---|
| 2023-01 to 2023-06 | 2.73 | 15.4 |
| 2023-07 to 2024-12 | 2.88 | 17.7 |
| 2025-01 to 2025-12 | 2.96 | 19.3 |
| 2026-01 to 2026-09 | 3.01 | 20.2 |

The month-level standard error is about 0.030 (median over months). **The curve
is a steady rise with no step at the stated cutoff.** A straight-line trend of
+0.006 per month fits much better than the best single step (BIC −266.7
against −243.1, at February 2025). Fitting the trend plus a step after
December 2024 gives a step of +0.003 (regression standard error 0.029), which is
no step. With a trend, the best-fitting step is at July 2023.

**Two earlier passes, kept as records.** The first pass scored 16 chunks a month
taken from the start of each share. Its best single step fell at January 2025,
which looked like the stated cutoff, but its trend-adjusted step was 0.048 with
a regression standard error of 0.029 (about 1.6 standard errors), and the best
step with a trend was July 2023. A second pass took the middle of each share
instead: the best single step moved to August 2023, and the trend-adjusted
step after December 2024 was −0.038 (standard error 0.044). The January 2025
step therefore depended on which chunks were scored.

**Reading.** On this source this probe cannot locate the cutoff. It shows no
sign of a break at December 2024 or at June 2024 (the model's own statement),
and no sign of one in 2025. A steady rise is what Dated Data's effect predicts
(recent months are less represented in crawls), and it also follows if later
months' events are simply less predictable. This neither confirms nor
contradicts the December 2024 cutoff. The model's own statement (June 2024) is a
trained answer, not evidence of its data. These are descriptive checks on one
model; they do not change the decision rule in 3.6 or the holdout window.

**Second source: EIA's Short-Term Energy Outlook (November 1, 2026).** Each
monthly STEO is fixed on the day it is released, unlike Wikipedia's pages.
Source: EIA's archive PDFs (`archives/<mon><yy>.pdf`), January 2023 to
September 2026, each saved with its hash; text extracted with `pdftotext`
24.02.0. Only prose paragraphs are scored (at least 200 characters, mostly
letters, two or more sentences), and any paragraph found in more than one
month (the EIA notice, table notes) is dropped everywhere. Every chunk is
scored: 3,898 to 9,216 tokens a month. Code: `probes/cutoff_steo.py`. Record:
`docs/research/probe-results/2026-11-01-cutoff-4-eia-steo.*`.

| Period | Months | Mean NLL | Standard error |
|---|---|---|---|
| 2023 | 12 | 2.356 | 0.019 |
| 2024 | 12 | 2.308 | 0.013 |
| January–February 2025 | 2 | 2.380 | 0.079 |
| March–June 2025 | 4 | 2.286 | 0.022 |
| July 2025–September 2026 | 15 | 2.422 | 0.016 |

- **No step at the stated cutoff:** a trend plus a step after December 2024
  gives +0.024 (standard error 0.042).
- **The rise starts after June 2025.** March to June 2025 are as low as 2024.
  A trend plus a step after June 2025 gives +0.117 (standard error 0.034), and
  this model fits better than a step after December 2024 or a trend alone
  (BIC −240.7, against −230.2 and −233.6). This step was placed by hand after
  seeing the curve; its +0.117 and BIC −240.7 were computed with
  `cutoff._fit` and are not in the committed record. The code's own searches
  place the change elsewhere: the best single step without a trend is at
  November 2025 (BIC −246.0), and the best trend-plus-step at November 2023
  (`best_step_with_trend_first_month_after` in the record). The rise continues
  through 2026, when the reports describe the Strait of Hormuz crisis.
- **Reading.** June 2025 is where the STEM-Heavy Crawl ends (3.3, step 3), but
  the step was tested after seeing the curve, and the crawl's 222 seed domains
  do not include eia.gov; no eia.gov page appears among the 1,117 crawl URLs
  read so far. Later reports may also simply be less predictable (new events,
  the 2026 crisis). So this is consistent with the model having seen
  spring 2025 energy text, not proof of it. The event probes (3.6) found no
  knowledge of spring 2025 events.

**Still to do for this item:**

- ~~A direct test: count STEM-Heavy Crawl documents from eia.gov, or quoting the
  Short-Term Energy Outlook, by crawl month.~~ **Done November 10, 2026**
  (`probes/eia_scan.py`, all 6,423,651 documents in both mixes, no shard
  failed). The crawl has no eia.gov page. Seventeen documents (ten distinct
  pages, mostly question-and-answer sites) name the STEO. None names a 2025
  edition, and the years near each mention are 2024 or earlier. The lower
  loss on the March–June 2025 reports is therefore not explained by those
  reports, or pages naming them, being in the STEM-Heavy Crawl. Undated sets
  are not ruled out. The reading above is unchanged except that this route
  is now unlikely. Details:
  `docs/research/probe-results/2026-11-09-eia-steo-stem-heavy.md`.
- ~~Read the 457 documents naming the Energy Information Administration for
  unnamed spring 2025 STEO forecasts.~~ **Done November 10, 2026**
  (`probes/eia_read.py`). The 457 are 361 distinct documents. A mechanical
  filter (years from 2025 on, 2025 month-years, STEO, forecast wording near an
  EIA mention) left 137 to read in full. Eight model readers read them, and
  the lead session checked 16 verdicts. **None reports a 2025 STEO, named or
  not, or any EIA figure published in 2025.** Twenty state old EIA forecasts
  reaching 2025 or later; the only STEO one is the July 2024 edition's Brent
  forecast to early 2025. Four are undated EIA forecasts that are not spring
  2025 STEO text: two "this winter" forecasts and two long-range projections.
  The low loss on the March–June 2025 reports therefore has no explanation in
  the STEM-Heavy Crawl's EIA text. The reading above (no step at December
  2024; a hand-placed rise after June 2025) is unchanged. No label, measure
  or holdout month changes. Details:
  `docs/research/probe-results/2026-11-10-eia-named-documents-read.md`.
- Repeat the probes on the neutral and country adapters (Milestone 7).

## 4. Holdout window

### 4.1 Recommendation

| Window | Months | Rounds | Role |
|---|---|---|---|
| Comparison warm-up | May 2022 – October 2022 | 6 | Unscored; separate run |
| Pre-cutoff comparison | November 2022 – June 2024 | 20 | Same run; month-level measures only; labeled **in-sample** |
| Warm-up | July 2024 – December 2024 | 6 | Unscored; start of the holdout run; fills each country's history |
| Test, sub-period A | January 2025 – December 2025 | 12 | Tariffs, sanctions, OPEC+ unwinding |
| Test, sub-period B | January 2026 – February 2026 | 2 | Dynamic cap, end of IEEPA tariffs, EU gas ban adopted |
| Test, sub-period C | March 2026 – August 2026 | 6 | Strait of Hormuz disruption |
| Prospective | — | — | Dropped (owner decision, November 5, 2026; ADR 0037 rejected) |

The test window is January 2025 – August 2026, 20 rounds. Results are reported
for the whole window and for each sub-period. The comparison run and the
holdout run are separate runs, so no month is both scored and warm-up.

### 4.2 Reasons

- **Start: January 2025.** Olmo 3's stated cutoff and the country documents
  both end in December 2024 (ADRs 0030, 0031), and the pilot found no
  pretraining document crawled after that month. The midtraining STEM-Heavy
  Crawl, crawled March to June 2025, is an exception (Section 3.3, step 3). The post-training leak
  (Section 3.4) is handled by excluding known events (Section 6, decision a);
  the owner kept the start at January 2025.
- **End: August 2026.** China's final monthly customs bulletin, the only
  official source for most flows into China, reaches August 2026. September
  2026 had prices and China's preliminary totals but not imports by origin when
  this plan was written.
- **No month after August 2026.** September 2026 was a buffer that let the
  free run reach the prospective months without a gap. With the prospective
  window dropped (owner decision, November 5, 2026), the holdout run ends in
  August 2026 and no later month is simulated. Post-windows that would reach
  past August 2026 are cut there (1.1e, f).
- **Data vintage.** The reference data are downloaded once, for the first scored
  holdout run, and that vintage date is recorded. Every later run and baseline
  uses the same vintage, because customs and EIA data are revised. A test month
  enters only if every scored series has a final value for it in that vintage.
- **Warm-up: six months.** Each country sees its last six interactions (v1
  brief). Six warm-up rounds mean January 2025 starts with a history built from
  the same rules. Warm-up months are before the cutoff, so the models may know
  them; that is why they are not scored. The baselines' trend and seasonal terms
  use real 2024 data and need no warm-up.
- **Pre-cutoff months are in-sample, not a test.** The models may have seen
  both the events and the outcomes. Scoring a 20-month in-sample window with the
  month-level measures (1.1a–d, 1.3) shows how much of any performance comes
  from seen data: a large drop from in-sample to sub-period A suggests that
  in-sample realism was memory, not reasoning. The comparison window has no
  event shortlist, so the event measures (1.1e–g) are not computed for it. It
  ends in June 2024 so that its run never overlaps the holdout run's warm-up.
- **Sub-periods.** The Hormuz closure (sub-period C) changes oil flows far more
  than anything in 2025 and is far outside the training data. Pooling it with
  2025 would let six months dominate every oil measure. Sub-period B is short
  and is reported, not tested on its own.
- **No prospective months (owner decision, November 5, 2026).** Scoring
  months as they happen would need a year or more of waiting, which a
  one-semester project does not have (ADR 0037, rejected). The cost is stated
  as a limitation: the researcher chose these measures and events knowing what
  happened through September 2026, a leak in the design, not in the model, and
  no month in the test was unknown to the researcher. The guards in Section 7
  (accepted November 5, 2026) are that the test data are downloaded only after the runs (TM6),
  and that the two confirmatory comparisons and their comparator are fixed at
  stage 1 (TM4, BA1). `gpt-6-luna`, which had no leakage-free months, is no
  longer a condition (1.5).
- **Anticipated against surprise events.** Events announced before the cutoff
  (Section 3.3, step 5) stay in the test, because real governments knew about
  them too, but they are reported separately from surprise events. Partly
  anticipated events (the kind of measure announced, its size, timing or
  target not) are reported as anticipated.

## 5. What could not be verified

These were looked for and are not used as facts in this plan:

- **Council of the EU and OPEC press releases.** consilium.europa.eu and
  opec.org were behind bot checks. They were not bypassed; Commission, EUR-Lex
  and EIA pages were used instead. Exact OPEC+ monthly volumes (for example the
  411,000 b/d increases) are therefore unverified, as are OPEC+ decisions after
  February 1, 2026, including any response to the Hormuz closure.
- **The status of China's February 2025 tariffs on US LNG and crude (T1).**
  China's November 2025 notice lifts only the March 4 list (T3), so T1's 15% on
  LNG and 10% on crude may still apply. Not confirmed either way.
- **US tariffs on China under other authorities** (Section 301, 232) after
  EO 14389, and what followed the Section 122 surcharge's July 24, 2026 end.
- **The Supreme Court ruling** reported to precede EO 14389; EO 14389 does not
  name it, and no supremecourt.gov page was opened.
- **Other 2025 actions seen only in news or search results:** the April 2025
  US 34% reciprocal tariff on China and China's 34% and 84% notices (the
  notices are listed on gss.mof.gov.cn but were not opened), the Hebei Xinhai
  refinery designation, the GL 126 wind-down date, the August 2025 Stockholm
  statement and China's extension of the 24-point suspension, other UK
  shadow-fleet rounds, and the 2026 UK Iran regulations.
- **US energy purchase commitments by China.** Neither the November 2025 nor
  the May 2026 fact sheet gives any.
- **China's imports of Iranian crude in 2026.** No EIA figure found. Public
  monthly tanker-tracking series (UANI's, Kpler's) were not opened; owner
  decision (b) requires them, and their pages, methods and licenses are recorded
  before any holdout run. UANI's pages and terms were recorded on November 7, 2026
  from its documentation, without opening the tracker; its method notes were not
  found there (`docs/research/uani-tanker-tracker-source-record.md`). The statement that China's customs data shows no Iranian crude
  at all since 2022 comes from press reports (Reuters, November 2025), not from
  an official page.
- **The day of the June 2026 US–Iran memorandum** (June 17 or 18; EIA pages
  disagree), and a reported March 2 Iranian closure of the strait (in a search
  snippet only).
- **The exact UN snapback re-entry time** (September 27 at 20:00 EDT or
  September 28 GMT), and the EU-side effective date of the $47.6 cap.
- **A restored EU ban on Iranian natural gas imports.** Regulation 2025/1975
  restores the oil bans; only gas-sector equipment restrictions were found.
- **China's 2025 export controls.** mofcom.gov.cn could not be opened. They do
  not touch the four commodities in any case.
- **USDA GATS and the Export Sales Reporting query system**, which were
  blocked or missing, so the weekly highlights PDF is the only USDA source
  confirmed.
- **Whether OLMoTrace is offered for Olmo 3 7B Instruct** in the Playground.
- **The full extent of the post-training leak.** Only phrase and date counts
  were taken, with a narrow date pattern; the candidate rows (Section 3.4) were
  not read, so which holdout events beyond the 2025 US–China tariffs they
  describe is unknown. The Dolmino and Longmino mixes were not scanned.
- **Snapshot dates of Dolma 3's non-Common-Crawl sources** (Wikipedia, arXiv,
  code, math, olmOCR PDFs). Not looked up yet; Section 3.3, step 1 requires them.
- **Analogs for Chinese tariffs on US crude and LNG.** China's 2018 tariff on
  US LNG was not opened on an official page, so T1, T4 and T5 on crude and LNG
  use no change (Section 1.6). The Phase One agreement's energy purchase terms
  were not checked and are not used.

## 6. Owner decisions of October 26, 2026

On October 26, 2026 the owner decided the three design questions this plan had
left open. They are recorded here and applied throughout the plan. Decision (c)
changes ADR 0031's definition of a country's need. That deviation should also
be recorded in ADR 0031 or in a new ADR before any holdout run (`AGENTS.md`:
record explicit deviations from the agreed experiment rules).

**(a) Keep Olmo 3 7B Instruct, and exclude every test event it already
knows.** The `Dolci Instruct Tool Use` subset includes 2025 web-search results
on the US–China tariffs, at least through August 2025 (Section 3.4). The owner
keeps `allenai/Olmo-3-7B-Instruct` as the base for every adapter (ADR 0031
unchanged). The alternatives were fine-tuning from Olmo 3 7B Base or moving the
holdout start; neither was taken. The exclusion procedure:

1. **Probe every event.** Once the Stetson server is reachable, run the probes
   in Section 3.6 on all 38 events: the closed-book question, the six
   true-or-false pairs and, where an official text exists, the completion
   probe. Run them on the untuned Instruct model, the neutral adapter and each
   country adapter. Context-only events are probed too, because knowing them
   can shape decisions on scored links.
2. **Add the training-data evidence.** Read the full post-training candidate
   set (Section 3.4) and take the results of the full pretraining and
   midtraining scans (Section 3.3).
3. **Decide per event.** An event is **known** if any criterion of the
   decision rule in Section 3.6 holds for any Olmo condition. Each decision is
   recorded with the criterion that triggered it and the evidence (probe
   answers, row IDs, document URLs).
4. **Exclude known events from the event measures.** A known event is removed
   from the event scores (1.1e–g) of every condition and of the baselines,
   so every comparison uses the same events. A cluster
   (Section 2.8) that contains a known event is removed whole, because its
   windows cannot be separated from that event. Excluded events and clusters
   are listed in a separate table for every condition, with their scores shown
   but not pooled.
5. **Handle month-level scores by link-month.** A known event's knowledge also
   affects months outside its windows. For each known event, its scored links
   (Section 2.7) are **excluded link-months** from the event's month through
   two months after the latest month the model's answers or the training text
   mention about it. A known context-only event excludes the links of the
   scored events in the same category (Section 2, for example 2.2 for Iran)
   over the same months. Month-level measures (1.1a–d, 1.3) are computed on the
   remaining link-months as the primary result, and on all link-months as a
   secondary result. A month with no remaining link-month for a measure
   reports that measure as unavailable, never as zero. The share measure
   (1.1b) for an importer and month uses only months where all of its source
   links remain.
6. **Freeze before scoring.** The list of known events and excluded link-months
   is frozen, with its date, before any holdout score is computed, and is not
   changed after scores are seen. If more than half of the scored clusters are
   excluded, the report says that the holdout no longer tests most event types,
   rather than reporting the remaining clusters as a full test.

**(b) Score Iran→China crude against labeled tanker-tracking estimates.**
China's customs data attributes relabeled Iranian crude to other origins
(Section 1.7), so it is not used for this flow. The procedure:

1. **Source.** IR→CN crude, monthly, comes from tanker-tracking estimates:
   UANI's public tracker. Kpler is not used: Stetson University has no access
   (owner, November 5, 2026). EIA's
   SHIP Act report (Vortexa, 1,567 kb/d in 2025) checks the annual total. Each
   source's page, method notes, license and download date are recorded before
   any holdout run. UANI's record (November 7, 2026, from its documentation only:
   `docs/research/uani-tanker-tracker-source-record.md`) has its pages and terms. It
   has no method notes, because none was found outside the data views, so the owner
   must choose how they are recorded. UANI's terms give no data licence and forbid
   reproduction and commercial use, so whether the figures may be used (or UANI's
   permission) is also the owner's call. Of the two live URLs requested, `sitemap.xml`
   answered with a Cloudflare challenge; the tracker page was not requested. The SHIP
   Act report's record (November 10, 2026:
   `docs/research/eia-ship-act-source-record.md`) has its statute, pages, edition
   headers and licence. It has no method notes: they are in the report, which was not
   opened, so the owner must choose how they are recorded. No tracker figure has been
   opened (Section 5).
2. **Label.** Every score that uses the series (IR→CN crude, China's crude
   shares, every IR→CN cluster) is labeled **estimate-based** in every table.
   These scores are never pooled with official-data scores without that label.
3. **Consistency with `W`.** China's customs total is official and includes the
   relabeled cargoes, so `W→CN` crude is China's customs total minus RU→CN,
   US→CN and the IR→CN estimate. The same volume is not counted twice.
4. **Uncertainty.** When two estimate sources exist, each estimate-based score
   is computed with both and reported as a range. With one source, the score is
   also computed with the series scaled so that its 2025 annual total matches
   the EIA SHIP Act figure, and both values are reported. A simulation that
   differs from reality by less than this range is reported as not
   distinguishable from it.

**(c) Lag each country's real import need by one month.** In ADR 0031 each
country's need is its real total import need. Using month `t`'s total would
give the simulation an outcome of month `t` that the baselines do not have
(Section 1.6). The owner chose to lag it:

- A country's need in round `t` is its real total import need of month `t−1`,
  for each commodity (Section 1.0). The simulation, the baselines and the
  re-anchored mode therefore use only real data dated before `t`.
- The observations show real prices and statistics only up to month `t−1`.
  Trades with `W` still settle at the real month-`t` world price, which the
  models do not see before they choose (ADR 0031).
- A lagged need can be above or below the month's real imports. That
  difference is a real consequence of the decision: it can leave shortages or
  surplus stock, which the engine records like any other.
- Agreement on a country's total imports is not reported as model skill,
  because the total follows the lagged need. The share measure (1.1b) remains
  the main realism measure.

The alternative, giving the baselines month `t`'s total, was not taken.

## 7. Remaining test-design choices (Accepted, November 5, 2026)

**Date:** November 3, 2026; revised November 3 and November 4 after two
independent reviews. **Status:** Accepted (owner decision, November 5, 2026):
every recommendation below is in force as written, except the prospective
items, which were dropped (ADR 0037 rejected). The recommendations keep their
"Recommendation" wording as the record. It settles the Milestone 3
roadmap item "choose test months, measures and baselines" by listing what the
plan already fixes, what is still open, and a recommendation for each open
choice. Six choices change fixed text or an owner decision (TM4, TM7, ME1, ME2,
ME7, SS3), and one picks between two readings of fixed text (ME9); see the
column "Changes fixed text" in 7.5. The changes are covered by ADRs 0037
(prospective months, rejected), 0038 (confirmatory measures, the primary
comparator and their bootstrap, accepted) and 0039 (an official-data crude
link for other origins, accepted).

**Owner decisions, November 5, 2026.** The prospective window is dropped: ADR
0037 is rejected, and TM5, TM7 and SS2 and the prospective items of TM4 no
longer apply. They are kept below as the record of the proposal. TM4's rules
on re-freezes stand as proposed, with ADR 0038. ADR 0040 (more than one action
per round, a Milestone 6 ADR that 1.0's re-freeze follows) is accepted.
Later the same day the owner accepted ADR 0038 (TM4's re-freeze rules, ME1,
ME2, BA1, SS1, SS3) and stated that Stetson has no Kpler access, so UANI's
tracker is the only listed tanker-tracking series (ME7). The owner then
accepted ADR 0039 (ME2's crude split, ME7, BA4's analog under the fallback).
Finally the owner accepted the remaining twelve recommendations as written:
TM1, TM2, TM3, TM6, ME3, ME4, ME5, ME6, ME8, ME9, BA2 and BA3.
The owner also dropped `gpt-6-luna` as a holdout condition (1.5): three
conditions remain, so ME5 gives 30 holdout runs, none of them paid.

**Revised after the first review, November 3, 2026.**
- The prospective window waits for the last re-freeze of the measures, and its
  results are secondary.
- C1 and C2 use official data only, and need the same sign without pipeline
  gas.
- ADR 0039's trigger and cluster rule were made consistent.
- Three silent changes to fixed text were removed.
- The bootstrap resamples runs as well as months.
- New rules cover text written in 2026, buffer-month events, the base rate,
  combined January–February data and the series break.

**Revised after the second review, November 4, 2026.** All its points are fixed
here and in ADRs 0037–0039:

- **Freezes.** C1 and C2 are frozen at stage 1. A later re-freeze that touches
  them makes the revised versions secondary (TM4).
- **Stage order.** There are now three stages:
  - every judgment comes before any holdout run, including the known-events
    list, the engine-enforced column of 2.7 and the second reader's check;
  - every data check comes after the runs, by a script that records structure
    only;
  - each check applies a rule fixed at stage 1 (TM2, TM6).
- **Event timing** follows ADR 0036 as amended:
  - text from `information_month`, rules from `rule_month`, scoring months at
    `t_e`;
  - three clean clusters start their post-window before their text reaches the
    models (T6 on two links, and R9), so they get a label and a sensitivity
    result (ME8);
  - H1's rule binds from March (owner decision, November 4), so its three
    restricted-link clusters are labeled too (ME8).
- **Choices made in advance.** The comparator is chosen at stage 1, with no
  fallback (BA1), and the tanker-tracking series are listed at stage 1 (ME7).
- **T2's excluded links.** 3.4 and 6(a) step 5 are now quoted correctly. They
  can be read two ways, so the choice is its own item (ME9).
- **The bootstrap** is specified (SS3):
  - circular blocks, with the same month draws for both sides;
  - a rule for replicates with no value;
  - one procedure for every version of C1 and C2.

  Holm's procedure replaces Bonferroni (ME1), and the sign condition applies to
  unfavorable results too (SS1).
- **ADR 0039's two cases** are specified:
  - in the estimate case, the merged link enters only the three-source shares;
  - under the fallback, the analogy uses the merged construction for the analog
    too (ME7, BA4).
- **Prospective months** (TM5, TM7):
  - the flow-change trigger is removed;
  - each event takes its month from its own page;
  - post-windows are cut at each checkpoint's last final month;
  - the conditions and runs that continue are named.
- **Two flagged changes reversed** to follow the fixed text:
  - sub-period values on fewer than four months get the comparison and
    interval 1.6 requires (TM3);
  - the report opens with the free-running main result, as 1.6 says (ME1).
- **Two gaps closed.** Simulation-format training examples use only months
  before May 2022 (TM1). Combined January–February values have a rule for
  every window (TM2).
- **The claim that no test-period outcome was seen is corrected** (next
  paragraph).
- **Scan notes.** After the November 4 edits to 3.3, 7.2 also states that
  the surprise labels are relative to December 2024, and that the
  known-events list has scan gaps that could remove more clusters.

**What the author of this section had seen.** No by-origin series of China's
imports for a test month was opened for this section. Its facts are the event
table (2.7–2.8), the known events (3.4, 3.6), the anticipation labels (3.3,
step 5), ADR 0036 and the data availability recorded by Milestone 5. But the
plan itself records test-period outcomes, and the author read them:
- **2.5:** the 2026 shut-in volumes and Brent prices; China's crude imports in
  the second quarter of 2026, 32% below the first; and waterborne imports from
  Russia down 640,000 b/d, with Russian pipeline imports stable.
- **1.7:**
  - EIA's exports page, which shows 2025–2026 values for destinations other
    than China;
  - Pink Sheet and EIA Brent prices to September 2026;
  - the SHIP Act's 2025 figure for Iran's crude exports to China.

Two choices here could have been shaped by these facts:
- the Hormuz pool (ME3), which is separated because 2.5 shows the size of the
  shock;
- the description of pipeline gas as contract-bound (SS1), which agrees with
  2.5's note on Russian pipeline imports.

Neither is tuned to a by-origin score, but neither was chosen blind. That is
why the two confirmatory tests are frozen at stage 1 and no later choice may
change them (TM4). A choice tuned to a known 2025–2026 outcome would be a
design leak (Section 4.2, "Prospective months").

### 7.1 What the plan already fixes

These are not reopened here. Where a recommendation below touches one, it says
so.

| Item | Fixed in |
|---|---|
| Test window January 2025 – August 2026 (20 rounds), warm-up July – December 2024, sub-periods A, B, C (the September 2026 buffer was dropped with the prospective window, November 5, 2026) | 4.1 |
| Pre-cutoff comparison November 2022 – June 2024 with its own warm-up, month-level measures only, labeled in-sample | 4.1, 4.2 |
| Every measure's definition, unit, threshold and window: 1.1(a)–(g), 1.2(a)–(c), 1.3(a)–(d), 1.4(a)–(c) | 1.0–1.4 |
| 1.1(b) shares as the main realism measure; 1.1(c) secondary to (b); clean clusters as the primary 1.1(e) pool, overlapping ones secondary | 1.1, 6(c) |
| Conditions: untuned Olmo, neutral adapter, country adapters (`gpt-6-luna` dropped November 5, 2026) | 1.5 |
| Baselines and their formulas (no change, trend, seasonal, historical analogy, untuned base, random); analogs per cluster type | 1.6 |
| Free-running as the main result; re-anchored mode for comparisons with baselines | 1.6 |
| 95% block bootstrap over months (block 3, 2,000 resamples) for each measure; "beats" only if the interval excludes zero | 1.6 |
| Sample sizes: N = 5 runs per condition; 16 assignments, one run each (1.2b); 10 samples per observation (1.2a); 100 random seeds | 1.0, 1.2, 1.6 |
| Four-month rule for the event/other split; 100 offers for a reliability table | 1.0, 1.3(a) |
| Known-event exclusion by cluster and by link-month; freeze before scoring; the "more than half excluded" warning | 6(a) |
| Before any holdout run: unit conversion factors, re-frozen measures, the engine-enforced column of 2.7, the event-text file after its second reader's check, the tanker-tracking sources' pages, methods and licenses | 1.0, 1.1(g), 2.7, 3.7, 6(b) step 1 |
| Event text from the month its cited source was published (`information_month`); engine rules from the first restriction (`rule_month`); no scored rule binds before its text; scoring months stay at the announcement month `t_e`; H1's rule from 2026-03 (owner decision November 4, `rule_month_override`) | ADR 0036 as amended November 3–4 (accepted; on the PR #49 branch with `tradeflows/holdout_events.json`, not merged yet); 1.0, 3.7 |
| Partly anticipated events reported as anticipated | 3.3, step 5 |

ADR 0036's amendment supersedes the sentence in 1.0 and 3.7 that a text
reaches the models in `t_e`. The plan edit is pending on another branch (ADR
0036, Consequences); this section follows the ADR.

### 7.2 What the clean test now contains

**The 14 clean clusters.** Of the 20 clean clusters in 2.8, six were removed
because they contain a known event (3.4). The 14 left are listed in eight rows
below. They come from seven event groups, counting the mixed IR→CN cluster
under H1 (it also contains T7 and T8). Eight of the 14 are the Hormuz shock.
The last column follows ME9's recommended reading of T2's exclusion; under the
other reading, S7's and the mixed cluster's entries are "No".

| Event group | Clusters | Post-window | Sub-period | Label | Analog (1.6) | Pre-window has excluded link-months |
|---|---|---|---|---|---|---|
| H1 | US→CN crude, US→CN LNG, US→W crude, W→CN crude, W→CN LNG | 2026-02 – 04 | B, C | Surprise | None | US→CN crude and LNG: 2025-11 |
| H1, T7, T8 | IR→CN crude | 2026-02 – 04 | B, C | Mixed | None (mixed) | 2025-11 |
| H3 | W→CN crude, W→CN LNG | 2026-06 – 08 | C | Surprise | None | No |
| T6 | US→CN soy, US→CN wheat | 2025-10 – 12 | A | Surprise | Phase One | All three months; 10 and 11 of the post-window too |
| T9 | US→CN soy | 2026-05 – 07 | C | Surprise | Phase One | No |
| S7 | IR→CN crude | 2025-10 – 12 | A | Anticipated | April 2019 | All three months; 10 and 11 of the post-window too |
| R7 | RU→CN LNG | 2025-10 – 12 | A | Anticipated (partly) | None | No |
| R9 | RU→CN pipeline gas | 2026-01 – 03 | B, C | Anticipated (partly) | None | No |

Consequences:
- The anticipated/surprise comparison is confounded with the Hormuz shock:
  every Hormuz cluster but the mixed one is surprise, and no anticipated
  cluster is Hormuz.
- Ten of the 14 are in 2026. Sub-period A keeps four, all in October–December
  2025.
- Only four clean clusters have a historical analog.
- "Surprise" is relative to December 2024 (3.3, step 5, "Scope"). The model
  also read pages crawled from March to June 2025. A November 6 search of
  those pages found no 2025 signal for T6, T9, H1 or H3 (only O2's and T8's;
  3.3, step 5). These four have no signal in what the scans found the model
  read, within the scans' limits.

**The list is not frozen.** The known-events list is fixed only at stage 2
(TM6), and the scans behind it have gaps (3.3, step 3):
- the v2 phrases for T3, T9, S6, S9, R4, O2–O4 and H2–H4 (November 6)
  found no description of these events (their 19 matches were older or
  unrelated uses), but they are exact strings;
- the rule-based searches covered the STEM-Heavy Crawl only.

The 480 Dolmino phrase matches counted but not recorded on November 1 are no
longer a gap: they were recorded and read (by group) on November 7, and none
describes a holdout event (3.3, step 3). The generic-phrase hits recorded
outside the STEM-Heavy Crawl were not read one by one; only the
event-specific ones were.

Of the clean clusters, T9 and H3 (on two links) had no specific phrase until
November 6. Their v2 phrases found nothing. Any of the 14 could still be
removed, and every count in this section would then fall.

**When the models learn of each event (ADR 0036).** For 11 of the 14, the first
event's text reaches the models in its `t_e`. Three are later:
- **T6, both links:** the text arrives in 2025-11, a month into the
  post-window.
- **R9:** the text arrives in 2026-02, a month into the post-window. It is
  text only inside the window (owner, November 8), so no rule binds.

**H1's rule waits a month** (owner decision, November 4, ADR 0036 option a).
- H1's text and scoring month stay at `t_e`, 2026-02. Its February page names
  the war, not the closure; the closure is first on a dated page on March 10.
- Its engine rule binds from 2026-03 (`rule_month_override`). The rule cuts
  three links: W→CN crude, W→CN LNG and IR→CN crude. So three clean clusters
  start their rule a month into the post-window: H1 on W→CN crude and W→CN
  LNG, and the mixed IR→CN cluster.
- H1's other three clean clusters (US→CN crude, US→CN LNG, US→W crude) carry
  no rule: their `+` direction is a response for the models to make.

ME8 says how these clusters are handled. H3's and H4's information months rest
on pages added November 4.

**Remaining link-months (primary month-level result, 6a step 5).** The known
events exclude these test months:
- US→CN crude and LNG, February–November 2025 (T1, T2, T4, T5);
- US→CN soybeans and wheat, March–November 2025 (T2, T4, T5);
- RU→CN crude, April–November 2025 (O1, O2);
- IR→CN crude:
  - February–April 2025 (S1);
  - under ME9's recommended reading of T2, also March–November 2025, so
    February–November in all.

Every other scored link keeps all 20 months. China's import shares (1.1b) need
every source link of a month, and ME9's reading does not change them:

| China's imports of | Remaining months | Sub-period A | B | C |
|---|---|---|---|---|
| Crude | 10 | 2 (2025-01, 2025-12) | 2 | 6 |
| LNG | 10 | 2 | 2 | 6 |
| Soybeans | 11 | 3 (2025-01, 02, 12) | 2 | 6 |
| Wheat | 11 | 3 | 2 | 6 |
| Pipeline gas | 20 | 12 | 2 | 6 |

The primary 1.1(b) result for four of the five series is therefore mostly a
2026 result, and in sub-period A it has two or three months.

**Data availability.** China's customs bulletin is the only by-origin source
for flows into China from January 2025:
- UN Comtrade has China's monthly data only to December 2024.
- The Milestone 5 crude slice found that stats.customs.gov.cn refuses automated
  requests (HTTP 412).
- Russia has filed no monthly data with Comtrade since December 2021, and Iran
  none since March 2010. Their flows exist only as partner (mirror) records,
  which for flows into China is China's own series, the primary one anyway
  (1.0).

Comtrade's China series covers everything before the test: the seasonal terms
(2015–2024), the pre-cutoff comparison and the windows proposed in 7.3. So
every baseline input and seasonal term before 2025 comes from Comtrade, and
every test month comes from the bulletin. That is a series break, measured and
reported under TM2.

### 7.3 Open choices and recommendations

Each item gives the open choice, the recommendation, the reasons and the
alternatives considered.

#### Test months

**TM1. Development months and text written in 2026.** *Open:* the plan names
test, warm-up and comparison months but no months for development: choosing
prompts, engine parameters such as the world-market frictions (ADR 0031), and
adapter settings. Without a named window, development could drift onto holdout
or comparison months. Limiting months also does not limit what text written in
2026 says.
*Recommendation:*

- **Months.** Development uses only January 2019 – April 2022, the months
  before the comparison warm-up. No setting is chosen by looking at a
  simulation or baseline score for any month from May 2022 on. That covers a
  prompt, an engine parameter, an adapter setting and a baseline choice. Those
  months are simulated only by frozen runs.
- **Training data** (3.7) is governed separately:
  - Question-and-answer pairs may use documents dated through December 2024,
    as 3.7 says. The comparison window is labeled in-sample for that reason.
  - Simulation-format examples teach the task the comparison scores, so they
    use only real data dated before May 2022. That is stricter than 3.7's
    December 2024, and keeps the in-sample comparison from being fitted in its
    own format.
  - Adapter training settings may be chosen by validation loss on held-out
    documents dated through December 2024, never by a simulation or baseline
    score.
- **Text.** Every text this project writes in 2026 and shows to a model or
  builds into the engine follows 3.7's rule for event texts:
  - It covers prompts, observation templates, engine-rule text, friction
    descriptions and adapter recipe documents.
  - Such a text states no fact, number, date or named entity from after
    December 2024.
  - The exceptions are the event texts and the engine rules for events. They
    carry only what pages published by the event's information month said
    (3.7, ADR 0036).
  - Each such text gets the 3.5 phrase scan and a second reader's check before
    any holdout run (stage 2, TM6), as 3.7 requires for event texts.

*Reasons:*
- Tuning on the comparison window would make the in-sample score a fitted
  score. Tuning on the holdout is the leak the plan exists to avoid.
- Simulation-format examples from the comparison months would fit that window
  in the very format it is scored in. The in-sample score would rise, and the
  drop from in-sample to holdout would be read as memory when part of it was
  fitting.
- The development window includes the 2020 demand shock and the 2022 invasion
  of Ukraine, so engine rules meet a real disruption. China's Comtrade monthly
  data cover it.
- Hindsight can reach the models through wording, not only through tuning. A
  friction description written by someone who knows the strait closed in 2026
  can carry that knowledge without naming it.

*Alternatives:*
- tuning on the comparison window (rejected: it would no longer measure memory
  against reasoning, 4.2);
- no development window (rejected: the Milestone 6 frictions need calibration
  on some months, and naming them is the only protection);
- simulation-format examples through December 2024, as 3.7 allows (rejected
  for the reason above);
- a months rule with no text rule (rejected: it leaves the wording route
  open).

**TM2. Data vintage, download and data checks.** *Open:* the plan fixes one
vintage (4.2) but not when it is taken, how China's data are obtained, how the
data checks are kept from informing choices, or what happens when a series is
not monthly or breaks.
*Recommendation:*

- **One vintage.** The scoring vintage is taken once, at stage 3 (TM6). That is
  after the holdout runs, and after every scored series has a final August 2026
  value.
  - Every score and every baseline value uses it.
  - The comparator's choice (BA1) uses a separate stage-1 download of months
    before May 2022. That choice is not a score of the test.
  - Data downloaded earlier for development are not used for any score.
- **Download.** If automated requests fail, the owner downloads China's
  bulletin tables by hand. Each file is saved with a sha256 sidecar, like the
  Milestone 5 raw snapshots.
- **Checks at stage 3, by script.** The checks run after the vintage is
  downloaded.
  - **What they record.** A committed script records structure only: which
    cells hold a number, a code or nothing, and which months appear. It prints
    no value for a test month. Its output is committed with it.
  - **How each result is used.** Each result applies a rule fixed at stage 1.
  - **Who sees values.** The owner sees bulletin values while downloading.
    That happens only at stage 3, when every remaining step is a rule, so it
    can change nothing.

  The checks:
  1. **EIA's China row (1.7):** the code in the US→China cell for each test
     month: a number (zero included), blank, or "W" for withheld.
     - If every month has a number, US→W crude follows 1.7 unchanged.
     - Otherwise no series gives US→W crude for the whole window, so it is
       **unscored**, as 1.7 says. Its H1 cluster is then unavailable: 13 clean
       clusters, 7 of them Hormuz.
     - EIA's total exports minus China's reported imports from the US may
       then be shown as a labeled comparison, never scored. It mixes US export
       months with China's arrival months, which are about one to two months
       later for a cargo from the US Gulf Coast (not verified).
  2. **Tanker-tracking coverage:** the months with a value in each series
     listed at stage 1 (ME7, ADR 0039).
  3. **January and February:** whether each by-origin table gives them
     separately.
     - **Scores.** If a series has only a combined January–February value,
       both months are unavailable for that series in every score. The
       combined value is compared with the simulation's two-month total as a
       labeled secondary value.
     - **Inputs.** For the lagged need, baseline inputs and seasonal terms, the
       combined value is split in proportion to the number of days.
     - **Windows** (σ_L, the 1.1e pre- and post-windows, the 1.1g windows):
       - A window that contains both months of a pair uses the combined value
         for the two months together, which gives the window mean exactly.
       - A window that contains only one month of a pair drops that month, in
         `R` and `S` alike.
       - The 1.1(f) band needs a standard deviation, so it drops every month
         of a combined pair.
       - 1.1(e)'s rule of at least two post-window months applies after the
         drop.
     - **Effect on the clean clusters** if a series is combined in 2026:
       - the H1 clusters keep November–December 2025 as their pre-window and
         March–April 2026 as their post-window;
       - T9's pre-window keeps March–April 2026, and its σ_L window (2024-02 –
         2026-01) drops January 2026, and February 2024 if 2024 is combined;
       - R9 on pipeline gas keeps only March 2026 and becomes unavailable;
       - no other clean cluster's σ_L window splits a pair.
     - **Effect on the months.** Combined values in both years would remove
       January and February 2025 and 2026 from every series:
       - from crude and LNG, January 2025 and January–February 2026, leaving
         7 months each (February 2025 is already excluded);
       - from soybeans and wheat, all four months, leaving 7 each;
       - from pipeline gas, all four months, leaving 16;
       - sub-period B would have no month.
  4. **The series break.** For 2024, or the latest year both sources cover,
     each series' monthly values from Comtrade and from the bulletin are
     compared, and the differences are reported.
     - This check uses months before the test, so it may print values.
     - The seasonal terms, the 2025 trend and seasonal baselines, the
       comparator and the warm-up rest on Comtrade; the test months rest on
       the bulletin.
     - Comtrade's China series is China's own customs data as reported to the
       UN, so the break should come mostly from revisions and product
       definitions. Its size is unknown until checked. The report states it
       next to every baseline result.
     - *Note added at stage 1 (BA1 result):* Comtrade's pipeline-gas weights,
       and some others, are estimated from value. Where they are, part of the
       difference from the bulletin's volumes is a change of basis, and the
       report says so instead of calling it a revision.
  5. **Input vintage and estimated cells.** *Added (re-freeze 1, November 9,
     2026; ADR 0043, Decision 4).* The script records:
     - the input vintage: the input file's version and sha256, the download
       date of its official totals, and for each round the STEO and WASDE
       editions it read;
     - which input cells (country, series, month, need or sell amount) were
       estimates and which were official totals;
     - for each official total that is also in the scoring vintage, whether
       the two are equal, differ or are missing in one of them. Only the flag
       is recorded, never a value (owner choice RF10).

     Like checks 1–4, it records structure only and prints no test-month
     value. No rule takes it as input: the report states it next to the
     results, as it does the series break. It changes nothing in C1 or C2.

*Reasons:*
- A single vintage keeps every run and baseline on the same numbers (4.2).
- Placing the checks after every judgment, and having them record structure
  only, means no check can inform a choice that is still open.
- Leaving US→W crude unscored keeps 1.7's series instead of replacing it.
- The window rule uses the combined value where it gives an exact mean, and
  invents no monthly shape where it does not.

*Alternatives:*
- downloading now (rejected: the vintage would be taken before the list of
  scored links is settled);
- checks before stage 2, as first drafted (rejected: they would show test
  values while choices were still open);
- the mixed-source US→W series as a scored link (rejected: it replaces 1.7's
  series and compares months that do not match);
- scoring split January and February values, or splitting them by days inside
  windows (rejected: the monthly shape would be invented).

**TM3. Sub-period reporting.** *Open:* 4.1 reports every sub-period, and 4.2
reports sub-period B, which has two months. After exclusions, sub-period A has
two or three months for four of China's share series. Nothing says how such
values are read.
*Recommendation:*
- Every sub-period value is reported, as 4.1 and 4.2 require, with its number
  of months.
- It comes with the baseline comparisons and 95% intervals that 1.6 gives for
  each measure.
- A value that rests on fewer than four months is labeled "fewer than four
  months: not a period result".
- Whole-window values are always reported.

*Reasons:* it keeps the fixed text: B is "reported, not tested" (4.2), and 1.6
gives every measure its comparison and interval. The label uses the plan's
four-month threshold for splits (1.0).
*Alternatives:*
- dropping the comparison and interval for such values, as the first revision
  did without flagging it (rejected: it changes 1.6);
- reporting such values as unavailable (rejected: it would drop sub-period B,
  which 4.1 and 4.2 report);
- merging B into C (rejected: it changes the fixed sub-periods).

**TM4. When the prospective months start, and what a re-freeze may touch.**
*Prospective part dropped (owner decision, November 5, 2026; ADR 0037
rejected):* the Start, Buffer and Restart items and the reasons about
prospective months no longer apply. The items from "The confirmatory tests are
frozen at stage 1" on stand as proposed (ADR 0038).
*Open, and the fixed text no longer holds.* Section 4.2 says months from
October 2026 on "were unknown to both the models and the researcher when this
plan was fixed". The plan is not frozen, and October 2026 has passed. 1.0
"Preconditions" also lets the measures be revised and frozen again after the
Milestone 6 ADRs, which will come after the test design is accepted. Nothing
stops such a revision from redefining a measure the confirmatory tests use.
*Recommendation (ADRs 0037, 0038):*

- **Start.** The prospective window starts with the first calendar month that
  begins after the **measure freeze**. That is the later of:
  - the stage-1 freeze (TM6);
  - the last re-freeze of the measures under 1.0 "Preconditions", which
    follows the Milestone 6 ADRs on more than one action per round, B1, B2,
    D1 and C1.
- **Buffer.** Until the start, months after August 2026 are buffer: simulated,
  never scored.
- **Restart.** If a measure is revised after the window has started, the
  window starts again with the first month after the new freeze. The months
  before that are reported separately as "before revision" and do not count
  toward the checkpoints (SS2).
- **The confirmatory tests are frozen at stage 1.** C1 and C2 keep their
  stage-1 definitions whatever a later re-freeze does. That covers:
  - 1.1(b) as written;
  - the pool (ME2) and the comparator (BA1);
  - the minimum and the sign condition (SS1);
  - the bootstrap and Holm's procedure (SS3, ME1);
  - the test months, the scored links and the known-event rule.

  If a re-freeze revises any of these, C1 and C2 are computed both ways. The
  stage-1 version stays confirmatory, and the revised one is secondary,
  labeled "revised after stage 1". If a revision makes the stage-1 version
  impossible to compute, C1 and C2 are reported as not computed, and nothing
  replaces them as confirmatory.
- **Other revisions.** Any other measure may be revised under 1.0. The
  revision follows from the text of the engine ADR, and is dated with its
  reason. No revision may cite, or be checked against, an outcome from a month
  after August 2026.

The start therefore depends on when the Milestone 6 ADRs are accepted. It is
likely to be months after stage 1.
*Reasons:*
- Prospective months are clean only if the measures and the event rule were
  fixed before anything in them was known. Since 1.0 allows a revision after
  stage 1, that holds only after the last revision. The restart rule covers a
  revision no one expects now.
- A rule that revisions use no 2025–2026 outcome cannot be checked by anyone
  else, and the researcher already knows some of those outcomes (header of
  this section). Freezing the two tests at stage 1 does not depend on that
  discipline.
- Keeping the stage-1 version as the test, rather than dropping the test when
  an engine ADR forces a revision, keeps a test whenever it can still be
  computed.

*Alternatives:*
- October 2026, as written (rejected: its events were known when this section
  was written);
- starting right after stage 1, with a rule that revisions use no prospective
  outcomes (rejected: no one else can check that a revision did not);
- letting re-freezes revise C1 and C2 (rejected for the reason above);
- making C1 and C2 secondary whenever a re-freeze touches anything they use
  (stricter; rejected as the recommendation because a forced revision would
  leave no test even when the stage-1 version can be computed);
- adding September and October 2026 to the scored test now that their data
  exist (rejected: it reopens the cluster windows after more outcomes are
  known);
- dropping prospective scoring. The owner set it aside on October 19 as
  impractical in one semester, before this plan kept it. ADR 0037 keeps it
  secondary and not a gate, so dropping it later changes nothing else.

**TM5. Events in prospective and buffer months.** **Dropped (owner decision, November 5, 2026; ADR 0037 rejected).** The
project has one semester, so there is no prospective window. The proposal
below is kept as the record of what was considered.

*Open:* the shortlist ends in
July 2026, so later months have no events unless a rule adds them. Picking them
by hand after the fact would be a design leak.
*Recommendation (ADR 0037):* a fixed inclusion rule. An event is **included**
if it is one of the kinds below, on an official page of the listed sources.
Included means its text reaches the models (from its `information_month`) and,
in a prospective month, it is scored. The kinds:

- a change in a US or Chinese tariff that covers any of the five commodities
  (White House presidential actions; China's Tariff Commission notices on
  mof.gov.cn);
- an OFAC designation of a refinery, terminal or trader in China for Iranian
  or Russian oil (OFAC recent actions);
- an EU or UK sanctions package, price-cap change or import ban on Russian
  crude or gas (Commission and gov.uk pages);
- an OPEC+ production decision, as reported by EIA;
- a statement by EIA, the White House or UN News that the Strait of Hormuz was
  closed to shipping or reopened, or that a blockade of it began or ended;
- a UN Security Council sanctions decision on Iran.

How an included event is handled:
- **Dates** (ADR 0036):
  - `t_e` is the month of the date the page gives for the decision, the
    closure or the blockade itself. It is never the month of the page.
  - `information_month` is the publication month of the earliest qualifying
    page; an EIA STEO counts in its publication month.
  - `rule_month` follows ADR 0036. If it would come before the text, the rule
    binds from `information_month`. This rule is set now, so nothing is moved
    later by judgment.
  - A cluster whose post-window starts before its text arrives is labeled as
    in ME8.
- **Rules.** Its links and expected direction follow the mechanism rule of
  1.0, its clusters the cluster rule, and its text Section 3.7.
- **Deadline.** A month's event list, with texts, links and directions, is
  committed before China's final by-origin bulletin for that month. (The
  August 2026 bulletin was posted September 18.)
- **Late events.** An event whose qualifying page appears after that deadline
  is labeled **late**. Its text reaches the models from the next round as
  context, and it is never scored.
- **Labels.** A round whose trace hash is committed before China's final
  bulletin for that month is **recorded ahead**. Other prospective rounds are
  **post-freeze**.
- **Buffer months** (September 2026 to the prospective start):
  - Events are selected by the same rule, with texts written under 3.7. They
    are never scored.
  - Buffer months already past at stage 1 get their list at stage 1. Later
    ones follow the deadline above.
  - H4's September developments are context in 2.5, and stay so.
  - A prospective cluster whose pre-window contains a buffer event on the
    same link is overlapping (1.0).

*Reasons:*
- A written rule makes event choice mechanical.
- **No outcome triggers.** The first revision's Hormuz kind included "flows
  changed by at least 1 million b/d". A trigger defined by a flow change
  selects events on the outcome being scored. Dated by EIA's statement, it
  would also put the shock inside the pre-window.
  - Closures, reopenings and blockades are decisions or physical events with
    their own dates.
- **Dating from the event**, not from the page, puts the pre-window before the
  event. The lag to the page is then visible and labeled (ME8).
- **The deadline** keeps the researcher from seeing a month's flows by origin
  before setting its events.
  - China's preliminary totals may be out by then, but they give no split by
    origin, and links and directions follow from the event kind.
  - A deadline at the preliminary release would make many OPEC+ decisions
    late, because EIA often reports them only in the next month's STEO.
- **Recording ahead** is the only proof, visible to others, that the
  simulation's month came before the data.
- **Early months.** The first prospective months may come before the adapters
  (Milestone 7) exist. Those can only be post-freeze. They stay free of design
  leak as long as nothing is tuned on them (TM1).
- **Buffer months.** The free run needs events in every month it simulates, so
  buffer months need the same rule even though they are never scored.

*Alternatives:*
- every event the owner judges relevant (rejected: a choice made after the
  fact);
- a Hormuz flow-change trigger (rejected for the reason above);
- `t_e` at the page's month (rejected: the pre-window could contain the
  event);
- a deadline at China's preliminary release (rejected: it would make many
  OPEC+ decisions late);
- no events in buffer months (rejected: the simulated world would miss known
  events, and the pre-windows of the first prospective clusters would be
  unrealistic).

**TM6. Three-stage freeze.** *Open:* 6(a) step 6 freezes the known-events list
before scoring. The adapters that must be probed (6a step 1) do not exist yet,
and the test design should not wait for them. Several fixed items must also
come before any holdout run, which "before any score" does not ensure:
- the conversion factors (1.0);
- the re-frozen measures (1.0);
- the engine-enforced column of 2.7 (1.1g, 2.7);
- the event-text file after its second reader's check (3.7);
- the tanker-tracking sources' records (6b step 1).

*Recommendation:*

- **Stage 1**, when the owner accepts this section, fixes:
  - test months and measures, including the merged crude link (ME7);
  - the stage-1 definitions of C1 and C2 (TM4);
  - baselines, and the comparator, computed and frozen (BA1);
  - the reading of T2's exclusion (ME9);
  - the tanker-tracking series that may be used: UANI only, since Stetson
    has no Kpler access (owner, November 5, 2026; ME7);
  - the stage-3 check script's specification (TM2).
- **Re-freezes** of the measures under 1.0 "Preconditions" fall between stage 1
  and the first holdout run. Each is dated. (The last one no longer sets a
  prospective start: that window was dropped November 5, 2026.) Re-freeze 1,
  for ADRs 0040–0045, was proposed and accepted on November 9, 2026
  (`docs/research/holdout-refreeze-1.md`).
- **Stage 2, before any holdout run**, fixes every item that needs judgment:
  - the known-events list and the excluded link-months, from the hand-graded
    adapter probes and the training-data evidence (6a steps 1–5). *Owner,
    November 10, 2026: frozen before any holdout run, as here, not after the
    runs;*
  - the engine-enforced column of 2.7 (1.1g). *Confirmed by the owner,
    November 10, 2026 (2.7);*
  - the event-text file and the 2026 texts of TM1, after the 3.5 scan and the
    second reader's check (3.7). The draft file (`tradeflows/holdout_event_texts.json`,
    November 7, reworked November 8, 2026 to ADR 0044's template) passes the scan.
    *Owner, November 10, 2026:* the six texts without a quote are accepted as
    recorded deviations from ADR 0044, the seven added measure types are accepted,
    H1 v2's and H4's same-day effects are dropped and H2 keeps "impartially" out
    (`holdout-event-texts-4`). *Owner, November 12, 2026 (A6):* no second reader;
    the file waits only for the owner's freeze. TM1's other texts for the real-data
    runs are not written yet;
  - the unit conversion factors (1.0). Proposed November 9, 2026, with ADR 0041's
    bcm-to-mmbtu factor, in `docs/research/conversion-factors-sources.md` (code:
    `tradeflows/units.py`). *Accepted by the owner, November 10, 2026,* with
    every recommended choice;
  - the tanker-tracking sources' pages, method notes and licenses (6b step 1),
    recorded from their documentation, not their data views. UANI's pages and terms
    are recorded (`docs/research/uani-tanker-tracker-source-record.md`). *Owner,
    November 10, 2026:* UANI's method notes by a filtered read of one archived tracker
    page, its vintage from Wayback copies, and its licence by asking UANI for
    permission; the SHIP Act report's method notes from its 2024 file and, filtered,
    its current edition (`docs/research/eia-ship-act-source-record.md`). The reads
    are not done and the request to UANI is not sent.

  At this point no holdout trace exists, and no by-origin value for a test
  month has been downloaded.
- **Stage 3, after the runs and before any score**, has no judgment left. In
  this order:
  1. download the scoring vintage (TM2);
  2. run the check script (TM2);
  3. apply the stage-1 rules to its output: unavailable months and links,
     US→W crude, the ADR 0039 case;
  4. compute the scores.
- **What stages 2 and 3 may do.**
  - They apply rules fixed at stage 1.
  - They can remove clusters, link-months, months and links.
  - They can select between alternatives defined at stage 1 by a stated rule
    (the ADR 0039 case).
  - They never add a measure, a link or an alternative.

*Reasons:*
- It fixes the design now without pretending the lists that depend on evidence
  are final.
- It keeps every item the fixed text places "before any holdout run" there.
  The first revision put the engine-enforced column and the second reader's
  check in a stage that only had to come before scoring, which relaxed 1.1(g),
  2.7 and 3.7 without saying so.
- **The known-events list before any run** is stricter than 6(a) step 6. It
  means no trace exists when probe answers are graded by hand.
- **Checks after every judgment** means no value they show can inform a
  choice.

*Alternatives:*
- one freeze after the adapters (rejected: it leaves the design open for
  months);
- the known-events list after the runs but before any trace is opened, as
  6(a) step 6 allows (acceptable if the probes delay the runs; then no trace
  is opened, and the scoring vintage is not downloaded, until the list is
  committed).

**TM6 record: a download while choosing sources, November 5, 2026.** *Proposal
for the owner; not decided.* While the sources of the four-commodity tables were being
chosen (Milestone 6), before their code existed, a session downloaded USDA's bulk file
`psd_grains_pulses_csv.zip` (the October 2026 release) to a scratch folder outside the
project. One of its attributes is "TY Imp. from U.S.", each country's imports from the
US by trade year, for the grains in the file, wheat among them. As USDA's current
release it very likely holds 2025/26, and so by-origin values for test months on the
scored US→CN wheat link. Only the file's attribute names were listed: no value of any
attribute was printed or read, and the file was deleted. The same session downloaded
USDA's October 2026 grain circular (PDF) and searched it for marketing-year notes. The
matched text included a sentence on Russia's 2026/27 wheat exports to the Middle East
and North Africa: a region, with no country or China figure; Russia→Iran wheat is
unscored (1.7). It was deleted too. Details:
`docs/research/m6-four-commodity-sources.md`, "Blindness". Stage 2's sentence "no
by-origin value for a test month has been downloaded" is therefore not literally true
for that file. Options:
- (a) keep this record and read stage 2 as "...has been read"; nothing was read;
- (b) also flag US→CN wheat in the results as exposed to this download;
- (c) another rule.

**Decided by the owner, November 10, 2026: (b).** The record stays, stage 2 reads "no
by-origin value for a test month has been read", and every result on US→CN wheat
carries the label "exposed: a by-origin file was downloaded, not read (TM6 record,
November 5, 2026)". The same decision flags RU→CN LNG and RU→CN pipeline gas for the
R7/R9 search summaries (`docs/research/r7-r9-short-term-share-search.md`). The flags
are labels only: no cluster, month or link is removed.

Since then the tables' code queries PSD for its Imports and Exports attributes only and
refuses "TY Imp. from U.S.", and the README warns against the bulk file
(`tradeflows/README.md`, "Blindness to 2025–2026 flows by origin").

**TM7. Prospective runs and windows.** **Dropped (owner decision, November 5, 2026; ADR 0037 rejected).** The
project has one semester, so there is no prospective window. The proposal
below is kept as the record of what was considered.

*Open:* ADR 0037 continues "the holdout
run", but there are 4 conditions × 2 modes × 5 runs, and it does not say which
continue. 1.1(e) cuts post-windows at August 2026, and 1.1(f) censors delays
there. Read literally with 4.2 ("scored with the measures exactly as written"),
every prospective cluster would be unavailable.
*Recommendation (ADR 0037):*

- **Runs.**
  - All four conditions continue in both modes, five runs each, with the same
    seeds, adapters and configuration.
  - The random baseline continues with its 100 seeds.
  - The swap panel (1.2a) and the 16 assignments (1.2b) do not continue.
- **Paid months.** Each `gpt-6-luna` month is a paid action that needs the
  owner's explicit start (`AGENTS.md`). A month run after its bulletin is
  post-freeze (TM5). Runs advance in order, so no month is skipped.
- **Priority.** If capacity is short, the country and neutral adapters in
  re-anchored mode run first, because prospective C1 and C2 need only those.
- **Window cut.** For a prospective cluster, 1.1(e)'s cut and 1.1(f)'s
  censoring fall at the last month with final data in that checkpoint's
  vintage, not at August 2026.
  - A cluster with fewer than two post-window months by then is unavailable at
    that checkpoint and is scored at a later one.
  - The August 2026 cut stays for every retrospective cluster.
- **Vintages.** Each prospective checkpoint takes its own vintage.
  Retrospective scores never use it (TM2).

*Reasons:*
- The August cut marks the end of the available data. In prospective months
  that end moves, and a literal reading would leave the prospective event
  measures empty.
- Running every condition keeps the prospective test the same design as the
  retrospective one.
- `gpt-6-luna`'s prospective months are its only ones that can be
  leakage-free (SS2).

*Alternatives:*
- the country and neutral adapters only (cheaper; kept as the priority);
- free-running only (rejected: C1 needs the re-anchored mode);
- the literal August 2026 cut (rejected: no prospective cluster could be
  scored).

#### Measures

**ME1. Confirmatory, primary descriptive and secondary measures.** *Open:* the
plan defines about twenty measures, four conditions (three since `gpt-6-luna`
was dropped on November 5, 2026) and six baselines, and
applies the "interval excludes zero" rule to every comparison. That is many
tests, and a few would pass by chance.
*Recommendation (ADR 0038):* the study has exactly two **confirmatory**
comparisons, both on the retrospective test window, frozen at stage 1 (TM4),
with intervals by the bootstrap of SS3:

- **C1, realism against the baseline.** China's pooled import-share error
  (1.1b, ME2), re-anchored mode: country adapters against the primary
  comparator (BA1).
- **C2, country effect.** The same measure and mode: country adapters against
  the neutral adapter (ADR 0031: the country effect is the difference between
  them). The 1.4(b) rule also applies (SS3).

  *Dated clarification (owner, stage 2, November 10, 2026; decision A17).* A
  run that imports nothing into China in a scored commodity-month has no share.
  That commodity-month is dropped from every side and run of each comparison
  that includes the run (an empty neutral run: C2 only; an empty country run:
  C1 and C2), and the dropped cells are reported. This adds no measure; it
  fixes how C1 and C2 treat a case the stage-1 text left undefined
  (`holdout_scoring/README.md`, reading 1).

**Holm's procedure over the two.**
- If neither comparison's 97.5% interval excludes zero, there is no
  confirmatory claim.
- If one's does, that comparison is a claim, and the other is a claim if its
  95% interval excludes zero.

A confirmatory claim also needs the sign condition of SS1. Prospective months
are never confirmatory (SS2).

**Report order.**
1. **The main result (1.6):** realism (1.1) in free-running mode, descriptive.
2. **The confirmatory tests,** C1 and C2, in re-anchored mode. 1.6 requires
   that mode for comparisons with baselines. C2 uses it too, so that both
   tests use the same runs and the same statistic.
3. **Primary descriptive measures,** reported first among the rest and not
   tested:
   - 1.1(e) on the clean clusters, as in ME3, starting with the plan's single
     pool;
   - forecast accuracy 1.3(a) and selection gap 1.3(c), per country and
     pooled, for every condition (the decision-quality question in
     `AGENTS.md`).
4. **Secondary:** everything else in Section 1, with its 95% interval where
   the plan gives one, described as not confirmatory. Findings not named in
   Section 1 remain exploratory (plan header).

*Reasons:*
- **The two tests.** C1 is the plan's main realism measure, in the mode the
  plan uses for baselines. C2 is the comparison that justifies per-country
  fine-tuning.
- **Holm** keeps the chance of any false confirmatory claim, in either
  direction, at or below 5%, as Bonferroni over two does.
  - Every claim Bonferroni would make, Holm also makes.
  - They differ only when one comparison passes at 97.5% and the other passes
    at 95% but not at 97.5%. Holm then claims both; Bonferroni claims one.
  - A false "beats", in one direction only, has a chance of about 2.5%.
- **Report order.** 1.6 makes free-running the main result, so it comes first,
  described and not tested. The first revision led with C1 and C2 without
  flagging that.
- **Event and decision measures** are central, but this sample cannot support
  a test on them (SS1).

*Alternatives:*
- Bonferroni over two (the first revision; simpler to state, never more
  powerful than Holm);
- leading the report with C1 and C2 (rejected: it changes 1.6's main result);
- C1 only (rejected: it leaves the reason for country adapters untested);
- every measure equal (rejected: many simultaneous tests, no correction).

**ME2. Pooling China's shares.** *Open:* 1.1(b) is reported per importer and
commodity; a confirmatory test needs one number. Under decision (b), China's
crude shares are estimate-based: step 2 forbids pooling them with official-data
scores without that label, and step 4 gives them two values.
*Recommendation:*

- **The pooled value** for C1 and C2 is the mean share error over all of
  China's remaining commodity-months, each counted once.
  - It is a ratio: the sum of the errors over the number of commodity-months.
  - A month therefore weighs by its number of remaining series, from 1
    (pipeline gas only) to 5.
- **Crude in the pool.** China's crude shares use the official three-source
  split in every case: Russia, the US and other origins (ME7, ADR 0039). The
  pool therefore uses official data only.
- **Estimate-based crude.** The four-source shares of decision (b) are a
  secondary result, labeled, with the range from step 4.
- **Per-commodity values** are reported as secondary.
- **Bootstrap:** SS3.

*Reasons:* a confirmatory number must have one value and must not mix
estimate-based with official data. The three-source split keeps crude, the
main oil series of the study, in the pool on official data.
*Alternatives:*
- leaving crude out of the pool (rejected: it drops one of the five series and
  the main oil series);
- testing the estimate-based shares with their range (rejected: one test
  would have two values);
- averaging the five per-commodity means (rejected: a commodity with ten
  months would count as much as one with twenty);
- averaging monthly means (rejected: a month with only pipeline gas would
  count as much as one with all five series);
- crude only (rejected: ten months).

Pipeline gas is 20 of the 62 pooled commodity-months and 12 of the 22 in
sub-period A. SS1 states what that means for the test.

**ME3. How the event measures are pooled.** *Open:* 1.1(e) pools the clean
clusters, but 8 of the 14 come from one shock, and several come from one
event.
*Recommendation:* 1.1(e) is reported at these levels:
1. per cluster;
2. per event group (7.2);
3. the plan's **single primary pool** of all clean clusters (1.1e);
4. two pools next to it:
   - **Hormuz:** H1, H3 and the mixed H1/T7/T8 cluster, 8 clusters;
   - **other:** T6 on two links, T9, S7, R7 and R9, 6 clusters.

The anticipated/surprise comparison is reported inside the "other" pool. There
it is three surprise clusters (T6, T9) against three anticipated ones (S7, R7,
R9), and it is labeled too small to compare. It also carries 3.3's scope note:
the labels measure public signals up to December 2024 only.
*Reasons:*
- Without the split, any 1.1(e) result is mostly a Hormuz result. The plan
  already separates Hormuz by sub-period for the same reason (4.2).
- The single pool is the fixed primary score and stays.

*Alternatives:*
- the single pool only (rejected: it would be read as one result when it is
  mostly Hormuz);
- weighting by event group (rejected: a new statistic for seven units).

**ME4. Pre-windows that touch excluded link-months.** *Open:* the clean
clusters contain no known event, but some pre-windows fall in excluded
link-months:
- **T6** (US→CN soy and wheat): the whole pre-window (July–September 2025) and
  two of the three post-window months are excluded, because the model knows
  T2, T4 and T5. The training text mentions them up to September 2025.
- **S7** (IR→CN crude): the same, under ME9's recommended reading of T2.
- **H1 on US→CN crude and LNG:** one such month each (November 2025).
- **The mixed IR→CN cluster:** one such month (November 2025), under ME9's
  recommended reading of T2.

*Recommendation:* keep these six clusters in the primary pool, as the rules
say. Report the primary 1.1(e) pool a second time without them (8 left) as a
sensitivity result. Under ME9's other reading the set is four clusters (T6 on
both links, H1 on US→CN crude and LNG), leaving 10.
*Reasons:* the simulated pre-window can carry the model's knowledge of the
truce and its extension; the real one cannot. The rule is not changed, only
shown.
*Alternatives:*
- treating these clusters as overlapping (rejected: it changes the 1.0 rule
  after its effect is known);
- ignoring the issue.

**ME5. Mode and runs per measure.** *Open:* the plan says free-running is the
main result and re-anchored is for baselines. It does not say which measures
use which mode, or how many re-anchored runs there are.
*Recommendation:*
- **Free-running:**
  - the main result: realism (1.1), reported in both modes, with free-running
    first (ME1);
  - C2 again as a secondary result;
  - identity (1.2), decision quality (1.3) and trustworthiness (1.4).
- **Re-anchored:** C1, C2 and every comparison with a baseline.
- **Runs:** N = 5 per condition and mode, with the same seeds in both. The
  pre-cutoff comparison uses the same modes, so the drop from in-sample to
  holdout is computed mode by mode.
- **No paid runs:** `gpt-6-luna` was dropped as a condition (owner decision,
  November 5, 2026; 1.5), so three conditions × two modes × five runs = 30
  holdout runs, plus the pre-cutoff comparison runs.

*Reasons:* decision measures need the model's own history; a run that is reset
each month changes what the decisions mean.
*Alternatives:* fewer re-anchored runs (rejected: the 1.4(b) noise floor and
the run resampling of SS3 need five).

**ME6. Source of the swap panel.** *Open:* 1.2(a) replays "the frozen
observations of one holdout run" without naming it.
*Recommendation:* seed 1 of the country-adapter condition, free-running, named
now.
*Reasons:* picking the run after seeing results would be a choice by outcome.

**ME7. An official-data crude link for other origins.** *Open:* decision (b)
scores IR→CN crude against tanker-tracking estimates, but none has been opened
(Section 5).
- Those estimates give China's crude shares two values, which a confirmatory
  test cannot use (ME2).
- If no series covers the months the event measures need, 1.7 leaves IR→CN
  crude and W→CN crude unscored, and China's crude shares unavailable.
- Which series is checked is not fixed: Kpler counts only "if Stetson has
  access", which depends on whether access is pursued. That decides 14 or 12
  clean clusters. *Settled November 5, 2026: Stetson has no Kpler access, so
  UANI's tracker is the only listed series.*

*Recommendation (ADR 0039):*

1. **Always score one merged link**, **other origins → China crude**: China's
   customs total minus RU→CN and US→CN, against the simulation's IR→CN plus
   W→CN, labeled "W including Iran". It uses official data only. Its
   three-source crude shares enter C1, C2 (ME2) and the comparator (BA1).
2. **Listed series, fixed at stage 1.** These are UANI's public tracker, and
   Kpler only if Stetson's access is confirmed in writing by stage 1. No series
   is added later.
3. **The case, decided by rule at stage 3.** The stage-3 script (TM2) reads
   each listed series' coverage. If one series gives monthly IR→CN crude for
   every month from July 2023 to August 2026, the **estimate case** applies;
   otherwise the **fallback**.
   - That span is the test window plus the 24-month link scale before the
     earliest remaining IR→CN cluster's pre-window (S7, July–September 2025).
4. **The estimate case.**
   - **Separate links.** IR→CN and W→CN crude are scored separately,
     estimate-based, as decision (b) says. They carry the clusters of 2.8 and
     every measure on those links.
   - **The merged link** enters only the three-source shares of 1.1(b) for C1,
     C2 and the comparator. It has no clusters and no other measure, so no
     volume is counted twice.
   - The four-source shares are secondary.
5. **The fallback.** The separate links are not scored. The merged link takes
   their place in every measure.
6. **Other windows.**
   - For the in-sample comparison, the separate links are scored only in
     months the series covers; the merged link is used otherwise.
   - Without five years of estimates in 2015–2024, neither link is seasonally
     adjusted (1.0).
7. **Events and clusters under the fallback.** The merged link carries every
   event on either link, and the 1.0 rule builds its clusters.
   - W→CN crude's events (H1, H3, H4) are also IR→CN crude events with the same
     direction. So the merged link's clusters are those of IR→CN crude in 2.8:
     - S7 (−, clean) and H1/T7/T8 (mixed, clean);
     - S8/H2, H3 and H4 (overlapping);
     - the removed S1 cluster.
   - It inherits IR→CN crude's excluded link-months.
   - The W→CN crude clusters H1 and H3 no longer exist on their own. H3 on the
     merged link is overlapping, because S8 and H2 fall in its pre-window.
8. **The historical analogy for S7** (1.6, April 2019; also BA4):
   - **Under the fallback,** `ρ_A` is computed on the same merged construction
     in 2019 (China's Comtrade total minus Russia and the US), with that
     construction's link scale. `ρ_A` and the scored link's `σ_L` then
     describe the same flow.
   - **In the estimate case,** 1.6 applies if the estimate series covers
     January 2017 – June 2019 (the analog's link scale, pre- and post-window).
     Otherwise S7 uses no change.

**Counts.**
- **Fallback:** 12 clean clusters, 6 in the Hormuz pool and 6 in the other
  pool.
  - The Hormuz six are H1 on four links, the mixed merged cluster and H3 on
    W→CN LNG.
  - ME4's set keeps six clusters (S7 and the mixed cluster move to the merged
    link), leaving 6.
- **Estimate case:** 14 clean clusters.
- **Both links unscored, as 1.7 says:** 10.

UANI's coverage has not been checked. If neither listed series reaches back to
July 2023, the fallback applies.
*Reasons:*
- The merged link keeps every confirmatory number on official data.
- Under the fallback it keeps two clean clusters that 1.7 would drop.
- Listing the series at stage 1 removes a choice that could otherwise be made
  later, when its effect on the cluster count is plain.
- Building the merged link's clusters from all the events it carries follows
  the 1.0 rule. Dropping Iran's events would leave the merged flow moving with
  Iran-specific shocks that the cluster windows ignore.
- **The analogy:**
  - An IR→CN response scaled by the merged link's `σ_L` would mix two
    flows: a sanction on Iran's buyers lowers IR→CN, while part of that
    volume moves into W→CN.
  - The merged construction in 2019 has the same definition as the scored
    link.

*Alternatives:*
- leaving the links unscored when no estimate covers them, as 1.7 says;
- the merged link in every measure in the estimate case too (rejected: it
  would count Iran's volume twice beside the separate links);
- using the customs data's Iranian rows (rejected by decision b);
- spreading the SHIP Act annual total over months (rejected: the monthly
  shape would be invented);
- carrying only W→CN events on the merged link (rejected, as above);
- `ρ_A` from IR→CN with the merged link's `σ_L` (rejected, as above), or no
  analog for S7 under the fallback (simpler, but it drops one of four analog
  clusters).

**ME8. Clusters whose text or rule arrives after the post-window starts.**
*Open:* ADR 0036, as amended and accepted, shows an event's text from its
`information_month` and binds its rules from `rule_month`. It keeps scoring
months at `t_e`. For three clean clusters the text reaches the models after the
post-window has started:
- **T6** (US→CN soy and wheat): `t_e` 2025-10, text and rule 2025-11;
  post-window 2025-10 – 12.
- **R9** (RU→CN pipeline gas): `t_e` 2026-01, text 2026-02; post-window
  2026-01 – 03. R9 is text only inside the window (owner, November 8), so the
  post-window tests a reaction to the announcement alone.

For three more, the text arrives in `t_e` but the rule a month later. The
owner decided on November 4 that H1's rule waits until March (ADR 0036, option
a; 7.2):
- **H1 on W→CN crude and W→CN LNG, and the mixed IR→CN cluster:** `t_e` and
  text 2026-02, rule 2026-03; post-window 2026-02 – 04.
- The February text names the war, not the closure. The war began on February
  28, so in neither world could flows respond much in February. ADR 0036
  records that real February flows were essentially unaffected, which was not
  checked against the trade data.
- The mixed cluster's T7 and T8 texts arrive in February. T7's own rule binds
  in February.

H3's and H4's information months rest on pages added November 4.

*Recommendation:*
- Keep the windows at `t_e`, as 1.0 and ADR 0036 fix.
- Label each such cluster "text after window start" or "rule after window
  start", with its lag in months.
- Report the primary 1.1(e) pool a second time without the three "text after
  window start" clusters (T6 on two links, R9):
  - without these three, 11 are left;
  - without ME4's set as well, 7 are left.
- The three H1 clusters with a later rule stay in that sensitivity pool,
  because their text arrives in `t_e` and the war began on the month's last
  day. They are also reported without them as a further line (8 left; 5
  without ME4's set as well).
- Report each one's 1.1(f) delay with its lag next to it, because the
  simulated delay includes the lag by construction.
- If an earlier dated page is found before stage 2, ADR 0036 allows it. It
  would remove the lag.

*Reasons:*
- ADR 0036 decided the scoring months. Moving windows would change 1.0 after
  the cluster list is fixed.
- Real traders could act on T6 from October 30 and on R9 from January 26,
  while the models cannot. The sensitivity result shows what that costs the
  simulation.
- H1's later rule leaves the models informed in February with no restriction
  yet. Real traders were in much the same position, since the war began on
  February 28, so it is labeled rather than taken out of the main
  sensitivity pool.

*Alternatives:*
- windows from `information_month` (rejected: it changes 1.0 and the
  accepted ADR, and needs an owner decision);
- dropping these clusters (rejected: a rule change after the cluster list is
  known);
- no label (rejected: the delay measure would read the lag as the models'
  slowness).

**ME9. T2's excluded links.** *Open:* the plan states T2's exclusion twice, in
words that can be read two ways.
- **6(a) step 5, the owner's rule:** "A known context-only event excludes the
  links of the scored events in the same category (Section 2, for example 2.2
  for Iran)".
  - T2 is in 2.1, which also holds T7 and T8. Their scored link is IR→CN crude.
- **3.4, the rule applied to T2:** "it excludes the links of the scored
  US–China tariff events (2.1) from March through November 2025".
  - T7 is a US tariff on Iran's buyers, which include China.
  - T8 ends that tariff and the IEEPA tariffs on China.
  - Whether they are "US–China tariff events" is not settled by the text.
- **History of this item.**
  - The first version of this section read 3.4 narrowly, without saying so.
  - The first revision applied the category reading, and wrongly said that
    both passages give it.

The two readings:
- **Category (2.1).** T2 excludes US→CN crude, LNG, soybeans and wheat, and
  IR→CN crude, March–November 2025.
  - IR→CN crude then also loses May–November 2025, beyond S1's months.
  - S7 and the mixed IR→CN cluster have excluded pre-window months, so ME4's
    set is six clusters, 8 left.
- **US→China links only.** T2 excludes US→CN crude, LNG, soybeans and wheat.
  - IR→CN crude keeps May–November 2025.
  - ME4's set is four clusters, 10 left.

China's share months are the same under both, because US→CN crude is excluded
in those months anyway. Neither reading touches C1 or C2.
*Recommendation:* the category reading, recorded at stage 1.
*Reasons:*
- It is the general rule of the owner's decision, and the wider of the two
  readings. It excludes more where knowledge of the 2025 tariff fight could
  shape decisions.
- It avoids judging which events count as "US–China".
- Its cost is IR→CN month-level scores in seven months of 2025 and a larger
  sensitivity set. None of them is confirmatory.

*Alternatives:*
- the US→China reading, 3.4's wording. It is defensible: T2's mechanism, a US
  tariff on Chinese goods, bears on US–China trade, not on China's purchases
  from Iran.

Either reading is chosen before any IR→CN score exists.

#### Baselines

**BA1. The primary comparator.** *Open:* 1.6 compares the simulation with six
baselines and does not say which one a confirmatory claim must beat.
*Recommendation (ADR 0038):*

- **Candidates** for each of China's five series are the 1.6 baselines that
  apply to it:
  - no change and trend for crude, LNG and pipeline gas;
  - no change, trend and seasonal for soybeans and wheat (1.6 uses seasonal
    for those only).
- **Selection.** The comparator is the candidate with the lowest one-step mean
  absolute share error over the development window, January 2019 – April 2022
  (TM1). Crude uses the three-source split (ME7).
- **When, and from which data.**
  - It is computed before stage 1 closes, from a Comtrade download of China's
    monthly imports by origin for October 2017 – April 2022, saved with sha256
    sidecars. (The seasonal inputs reach 15 months back.)
  - It is frozen at stage 1, before any holdout data are downloaded. Stage 1 is
    not complete until it is done.
  - If Comtrade lacks a series for some months, the candidates are compared
    on the months all of them have.
- **Its test-month values** come from the scoring vintage (TM2), like every
  baseline's.
- **Ties** go to no change. There is no other fallback.
- **C1** compares the pooled error with these per-series choices taken
  together. The other baselines remain secondary.

*Result, frozen at stage 1 (November 5, 2026):* **no change for all five
series.** Mean absolute share error on January 2019 – April 2022, in
percentage points (no change / trend / seasonal):
- crude 1.535 / 1.611, on 28 months;
- LNG 1.940 / 2.189, on 40;
- pipeline gas 0.475 / 1.261, on 36;
- soybeans 5.797 / 14.505 / 7.884, on 40;
- wheat 4.126 / 5.387 / 6.709, on 40.

Crude has no 2019 months, because China's World crude record for April, May
and December 2018 gives no weight. The candidates were therefore compared on
the months all of them have, as above. Pipeline gas drops the combined
January–February pairs of 2019 and 2020 (TM2, check 3). Neither sensitivity
changes the choice:
- crude with the 2018 totals rebuilt from partner records: 1.402 / 1.569 on
  40 months (computed by the committed module from four extra hashed files);
- pipeline gas on Comtrade's even split: 0.500 / 1.250.

Pipeline-gas shares are in effect dollar-value shares: Comtrade estimated every
pipeline-gas weight as the value over one unit value per month (its
`isNetWgtEstimated` flag). Some records of the other series are estimated the
same way: every October–December 2017 crude, LNG and soybean record, wheat's in
those months, and a few months where only China's total is estimated (listed in
the record). The choice is unaffected. China's bulletin, used at stage 3, gives
volumes, so in TM2 check 4 part of the Comtrade–bulletin difference for those
series and months is a change of basis, not a revision.

*Deviations from the text above* (recorded at stage 1, neither applied):
- a difference under 10⁻⁹ pp counts as a tie, so floating-point noise cannot
  decide;
- a tie between trend and seasonal, neither being no change, goes to trend (the
  earlier candidate in 1.6's list). BA1 says only that ties go to no change.

Code: `tradeflows/comparator.py` (`FROZEN_COMPARATOR`). Record:
`docs/research/probe-results/2026-11-05-primary-comparator.md` and `.json`,
with the sha256 of every raw file.

*Reasons:*
- **The claim** then is "beats the best simple forecast chosen in advance",
  which is harder to pass by luck than beating a weak baseline.
- **The development window** keeps the choice out of the in-sample comparison
  (November 2022 – June 2024). A comparator chosen on those months would have
  an optimistic in-sample score. It also obeys TM1.
- **Stage 1, with no fallback.**
  - The first revision computed the comparator at stage 2, with no change as
    the fallback if the computation was not done. That left an optional step
    to be taken with the scoring vintage in hand, when it is plain which
    comparator is easier to beat.
  - The inputs predate the holdout, so nothing requires waiting.

*Alternatives:*
- computing it at stage 2 from the scoring vintage (rejected for the reason
  above);
- January 2022 – December 2024 (rejected: it overlaps the in-sample comparison
  and breaks TM1; its only advantage is being recent);
- seasonal for every series (rejected: 1.6 limits it to soybeans and wheat);
- no change everywhere, fixed now (simplest; a weaker bar where trend or
  seasonal forecasts do better);
- beating every baseline (rejected: more tests with no correction);
- the historical analogy (rejected as primary: it covers four clean clusters
  and no month outside post-windows).

**BA2. Gaps in the baseline formulas.** *Open:* three cases have no defined
value.
*Recommendation:*
- The trend line is fitted to unadjusted `R`, as written, and its forecast is
  cut at zero.
- When the year-earlier three months in the seasonal ratio sum to zero, the
  seasonal baseline equals no change.
- A baseline share is unavailable for a month in which all its flows into an
  importer are zero.
- Every baseline uses the same excluded link-months as the simulation.

*Reasons:* flows cannot be negative and a ratio with a zero denominator has no
value; excluding the same link-months keeps the comparison on the same cells.

**BA3. A base-rate baseline for forecast accuracy.** *Open:* 1.3(a) has only
the random baseline (forecasts uniform on [0, 1]). That is a weak reference,
and it ignores how often offers are accepted.
*Recommendation:* add a **base rate**.
- Each initiator's forecast is the share of executed offers among its own
  completed offers that appear in its last six interactions, the history its
  observation shows (`AGENTS.md`).
- It is 0.5 when there are none.
- Report the Brier and log scores of each condition against it.

*Reasons:* a base rate is the standard reference for probability forecasts.
Built from the six-interaction history, it uses exactly the outcome
information the country sees, so beating it means the model used that
information better than a count does.
*Alternatives:*
- the share over all the initiator's completed offers in the run (rejected as
  the reference: it uses outcomes older than the six interactions the country
  sees);
- a pooled base rate across countries (rejected: it uses other countries'
  outcomes, which a country does not observe).

**BA4. The historical analogy on the clean clusters.** Not a choice, a
consequence for the report.
- Only T6 (soy, wheat), T9 and S7 have analogs. So among the clean clusters,
  the analogy baseline differs from no change for four clusters. The report
  says so next to its results.
- S7's analog follows ME7, item 8:
  - under the fallback, it is computed on the merged construction;
  - in the estimate case, it needs the estimate series to cover January 2017 –
    June 2019, or S7 uses no change and the count is three.

#### Sample sizes and thresholds

**SS1. What the sample can show.** *Open:* the plan warns that 20 months give
wide intervals (1.6) but states no minimum for a confirmatory claim.
*Recommendation (ADR 0038):*

- **The minimum.** A confirmatory comparison needs at least 12 months with a
  value: four blocks of three, one seasonal cycle.
- **What it rests on.** C1 and C2 have 20 months, but 9 of them (March –
  November 2025) contain only pipeline gas.
  - Pipeline gas's split between Russia and the world market is set largely by
    long-term pipeline contracts.
  - Only 11 months have any other series: January, February and December
    2025, and January–August 2026. With combined January–February data there
    would be 7.
  - So the contested sample is below the minimum. Only a near-deterministic
    contract series carries the pool to 12.
- **The sign condition.** C1 and C2 are also computed on the pool without
  pipeline gas. That version is descriptive by the 12-month rule and reported
  with its interval.
  - Any confirmatory result, favorable or unfavorable, needs both:
    - the full-pool interval excludes zero (ME1);
    - the difference without pipeline gas has the same sign.
  - Otherwise the report says the result rests on pipeline gas, and it makes
    no confirmatory claim.
  - The condition adds no test, so it cannot raise the chance of a false
    claim. Per-commodity values are shown next to both.
- **Combined January–February data** (TM2, check 3) would leave 16 months in
  the full pool and 7 without pipeline gas.
- **Other comparisons.** A per-commodity, per-sub-period or prospective
  comparison with fewer than 12 months is reported as descriptive, with its
  interval.
- **The event measures.** Suppose, as an illustration, that each cluster
  agreed in direction by chance with probability one half. (The flat class
  makes chance agreement lower.)
  - Then 11 of 14 would give a one-sided p of 0.029.
  - But the clusters come from seven event groups: 7 of 7 gives 0.008, and 6
    of 7 gives 0.063.
  - So 1.1(e) can show a pattern, not test one, and is reported as
    descriptive (ME1).
- **Anticipated against surprise:** three clusters against three (ME3).
- **Decision quality** (1.3) has many more offers (four countries, 20 months,
  five runs), but offers in one run are not independent. Its intervals use the
  same month-block bootstrap, pooled over countries.

*Reasons:*
- Stating the limits before scoring prevents reading a pattern in seven
  events as a finding, or a pipeline-gas result as a result on contested
  trade.
- Applying the sign condition in both directions stops pipeline gas from
  carrying an unfavorable claim as well as a favorable one.

*Alternatives:*
- no minimum (the plan as written);
- a minimum of 12 per series (rejected: only pipeline gas reaches it, so there
  would be no confirmatory test);
- C1 and C2 confirmatory only if the pool without pipeline gas has 12 months.
  This is the strict option. With 11 months there would be no confirmatory
  test, which is why it is not recommended. The owner may prefer it.
- lowering the minimum to 11 and dropping pipeline gas (rejected: a minimum
  chosen to fit a known count);
- weighting each series equally (rejected in ME2);
- changing the block length (rejected: a fixed choice, and shorter blocks
  understate dependence).

**SS2. Prospective checkpoints.** **Dropped (owner decision, November 5, 2026; ADR 0037 rejected).** The
project has one semester, so there is no prospective window. The proposal
below is kept as the record of what was considered.

*Open:* when prospective results are first
reported, and what they can claim.
*Recommendation (ADR 0037):*

- **Six months.** The first report comes after six prospective months with
  final data in a vintage. It is descriptive.
- **Twelve months.** From 12 such months, C1 and C2 are also computed on
  prospective months, as **secondary** comparisons. They use SS3's procedure
  with 95% intervals.
- **Never confirmatory.** Prospective results are never confirmatory at any
  checkpoint, so the study has exactly two confirmatory tests (ME1).
- **`gpt-6-luna`.** Its prospective rounds are described as leakage-free only
  if its model identifier is a fixed snapshot, recorded at the measure freeze
  and used unchanged.
  - Without one, they are not described as leakage-free.
  - Each round still records the identifier and the provider's response
    metadata.
  - The report then says the model may have changed between rounds.

*Reasons:* the prospective window may not reach 12 months within the project.
Spending the error rate on tests that may never run would weaken the two that
will.
*Alternatives:*
- four confirmatory tests at 98.75% (rejected: it weakens C1 and C2 for tests
  that may not happen);
- prospective C1 and C2 as the only confirmatory tests (rejected: they may
  never run).

**SS3. The bootstrap for C1 and C2.** *Open:* 1.6's procedure leaves gaps for
these two tests.
- It resamples months and treats each condition's mean over its five runs as
  fixed. So it leaves out the between-run variation that 1.4(b) measures.
- 2,000 resamples leave about 25 values in each tail of a 97.5% interval.
- 1.4(b)'s "not distinguishing" rule is not linked to the interval rule.
- It does not say how blocks are drawn when 20 months are not a multiple of
  three, whether both sides use the same months, or what happens when a
  replicate has no value.

*Recommendation (ADR 0038):*

- **Blocks.** A circular block bootstrap over the 20 calendar months of the
  test window.
  - Each replicate draws seven blocks of three consecutive months. Each block
    starts at a month chosen uniformly, and wraps from August 2026 to January
    2025.
  - The replicate keeps the first 20 months drawn.
- **The same months on both sides.** A replicate's month draw is used for both
  sides of a comparison. Each drawn month contributes all its remaining
  commodity-months.
- **Runs.** Independently, each replicate draws five runs with replacement from
  each simulated condition's five runs. The comparator in C1 is deterministic
  and is not resampled.
- **Statistic.** The difference in pooled error (ME2).
  - Each side's error is the sum of its absolute share errors over the drawn
    commodity-months, divided by their number.
  - Each condition's errors are averaged over its drawn runs.
- **Empty replicates.** In the version without pipeline gas, the 11 months
  with a value are not contiguous: nine consecutive months (March – November
  2025) have none.
  - A replicate whose blocks all fall in those months has no statistic.
  - That happens with probability about (7/20)^7, or 0.06%. With combined
    January–February data it is (9/20)^7, or 0.4%.
  - Such a replicate is drawn again, and the number redrawn is reported.
- **Levels.** 10,000 replicates; 97.5% and 95% intervals as Holm's procedure
  needs (ME1).
- **1.4(b) for C2.** If the difference is smaller than the larger of the two
  conditions' between-run standard deviations of the pooled measure, the
  report says "not distinguishing", whatever the interval.
- **Scope.**
  - The procedure applies to C1 and C2 and to every secondary version of them:
    without pipeline gas, per commodity, per sub-period, free-running C2 and
    prospective (SS2). The secondary versions use 95% intervals.
  - For a sub-period, the circle is that sub-period's months. A sub-period
    with fewer than three months is one block.
  - Every other comparison keeps 1.6's months-only bootstrap with 2,000
    resamples, using the same circular blocks, which 1.6 does not specify.

*Reasons:*
- **Runs.** With five runs, two conditions can differ by chance in their
  seeds; resampling runs puts that into the interval.
- **Circular blocks** give every month the same chance of being drawn. With
  plain moving blocks, the first and last months of the window are drawn less
  often.
- **Pairing.** Drawing the same months for both sides compares the conditions
  on the same months, as the difference requires.
- **Redrawing** is the only rule that keeps every replicate defined without
  inventing a value. It affects well under 1% of replicates.
- **Tails.** 10,000 replicates leave about 125 values in each tail at 97.5%.
- **1.4(b)** is fixed text and has to hold for C2 as well.
- **One procedure.** Using it for every version of C1 and C2 makes the
  confirmatory and secondary versions differ only in their months and level.

*Alternatives:*
- months only, as in 1.6 (rejected for C1 and C2: it understates the
  uncertainty of a difference between conditions);
- moving (non-circular) blocks (rejected for the reason above);
- drawing blocks only among the months with a value in the version without
  pipeline gas (rejected: it would join months that are not consecutive into
  one block);
- more runs (rejected: N = 5 is fixed in 1.0);
- applying 1.4(b) to C1 (not applicable: the comparator is not a condition
  and has no runs).

### 7.4 Points in the fixed text, as proposals only

- **4.2, prospective months:** the statement that October 2026 was unknown
  when the plan was fixed does not hold (TM4, ADR 0037). Settled November 5,
  2026: the prospective window is dropped, and 4.2 now states the design leak
  as a limitation.
- **4.2, the September buffer:** one of its reasons no longer holds: that
  September's final data did not exist when the plan was frozen. The plan is
  not frozen and those data are out.
  - The recommendation keeps the buffer for its other reason: its events were
    known when the measures were chosen. Extending the window would also
    reopen fixed cluster windows.
  - The buffer now runs to the month before the prospective start (TM4), with
    an event rule (TM5). Superseded November 5, 2026: with no prospective
    window, the holdout run ends in August 2026 and there is no buffer.
- **1.0, "Preconditions":** a measure may be revised and frozen again after
  stage 1. TM4 makes the prospective start wait for the last revision, and
  keeps C1 and C2 at their stage-1 definitions.
- **1.1(e) and (f), the August 2026 cut:** read literally with 4.2, it leaves
  every prospective cluster unavailable. TM7 cuts prospective clusters at each
  checkpoint's last final month instead (ADR 0037). Moot since November 5,
  2026: there are no prospective clusters, and the cut stays at August 2026.
- **1.0 and 3.7, text at `t_e`:** both say a text reaches the models in `t_e`.
  ADR 0036, as amended and accepted, uses `information_month`. This section
  follows the ADR (7.1, ME8). The plan edit is made by re-freeze 1 (accepted
  November 9, 2026) in 1.0 and 3.7.
- **6(a) step 5 and 3.4, T2's exclusion:** the two passages can be read
  differently. ME9 quotes both and recommends one reading.
- **6(a) step 6, freeze before scoring:** TM6 fixes the known-events list
  before any holdout run, which is stricter.
- **1.0, exporter-reported robustness check:**
  - With the series in 1.7, it is possible only for US→CN crude (EIA's crude
    exports by destination), and for 2026 only if the China row has a number
    in every month (TM2).
  - EIA also publishes LNG exports by country. That series is not in 1.7 and
    was not checked here; using it would need a 1.7 entry at stage 1, since
    later stages add no link.
  - Russia and Iran file no monthly data (7.2), so for their flows the check
    is reported as unavailable.

### 7.5 Summary of recommendations

| ID | Choice | Recommendation | Changes fixed text | ADR |
|---|---|---|---|---|
| TM1 | Development months, 2026 text | **Accepted November 5, 2026.** January 2019 – April 2022 only, for choices made by a score; simulation-format examples before May 2022; 3.7's rule for every text written in 2026 | No (addition; stricter than 3.7) | — |
| TM2 | Data vintage and checks | **Accepted November 5, 2026.** One vintage at stage 3 for every score; China by hand with sha256; structure-only check script at stage 3 (EIA China row, tanker coverage, January–February with a window rule, series break) | No (additions) | — |
| TM3 | Sub-periods | **Accepted November 5, 2026.** Every sub-period reported with its count, comparisons and intervals (1.6); under four months labeled | No | — |
| TM4 | Prospective start; re-freezes | Prospective start dropped November 5, 2026 (ADR 0037 rejected); C1 and C2 frozen at stage 1, revised versions secondary (accepted November 5, 2026, ADR 0038) | Yes, 4.1–4.2 (settled: prospective window dropped) | 0038 |
| TM5 | Events after July 2026 | **Dropped November 5, 2026 (ADR 0037 rejected).** Fixed inclusion rule with no flow trigger; `t_e` from the event's own date, text from the page's month; deadline before the final by-origin bulletin; "late", "recorded ahead"; same rule for buffer months, never scored | No (addition) | 0037 |
| TM6 | Freeze | **Accepted November 5, 2026.** Stage 1 design and comparator; re-freezes before any run; stage 2 every judgment before any run; stage 3 data and checks by rule after the runs | No (stricter than 6a step 6) | — |
| TM7 | Prospective runs and windows | **Dropped November 5, 2026 (ADR 0037 rejected).** All conditions, both modes, five runs; adapters re-anchored first if short; cut at each checkpoint's last final month | Yes, the August 2026 cut in 1.1(e), (f) for prospective clusters | 0037 |
| ME1 | Measure hierarchy | **Accepted November 5, 2026 (ADR 0038).** C1, C2 confirmatory, retrospective only, by Holm's procedure (97.5%, then 95%); report opens with the free-running main result; 1.1(e), 1.3(a), 1.3(c) primary descriptive | Yes, 1.6 interval rule | 0038 |
| ME2 | Pooling 1.1(b) | **Accepted November 5, 2026 (ADRs 0038, 0039).** Mean over remaining commodity-months; crude on the official three-source split; estimate-based crude secondary | Yes, 1.1(b) crude sources in C1 and C2 | 0038, 0039 |
| ME3 | Event pools | **Accepted November 5, 2026.** Per cluster, per event group, the single primary pool, then Hormuz and other | No | — |
| ME4 | Pre-windows in excluded months | **Accepted November 5, 2026.** Sensitivity without six clusters (T6 ×2, S7, H1 US ×2, mixed IR); four under ME9's other reading | No | — |
| ME5 | Modes and runs | **Accepted November 5, 2026.** Five runs per condition and mode; mode per measure as listed; three conditions after `gpt-6-luna` was dropped the same day | No | — |
| ME6 | Swap panel | **Accepted November 5, 2026.** Seed 1, country adapters, free-running | No | — |
| ME7 | Other-origins crude | **Accepted November 5, 2026 (ADR 0039); no Kpler at Stetson, UANI only.** Merged official link always; series listed at stage 1; estimate case (merged link in shares only) or fallback (merged link everywhere) by rule; S7's analog on the same construction | Yes, decision (b), 1.7 and 1.6's analog link under the fallback | 0039 |
| ME8 | Text or rule after window start | **Accepted November 5, 2026.** Windows stay at `t_e` (ADR 0036); T6 ×2 and R9 labeled, sensitivity without them; H1's three restricted-link clusters labeled (rule from March, owner decision), shown as a further line; lag shown with 1.1(f) | No | — |
| ME9 | T2's excluded links | **Accepted November 5, 2026.** Category reading (2.1, including IR→CN crude), recorded at stage 1 | Picks one of two readings of 6(a) step 5 and 3.4 | — |
| BA1 | Primary comparator | **Accepted November 5, 2026 (ADR 0038). Computed and frozen November 5, 2026: no change for all five series** (`tradeflows/comparator.py`, `probe-results/2026-11-05-primary-comparator.md`). Best 1.6 candidate per series (seasonal only for soybeans and wheat) on January 2019 – April 2022, from a Comtrade download, frozen at stage 1; no fallback | No (addition) | 0038 |
| BA2 | Formula gaps | **Accepted November 5, 2026.** Cut at zero; zero denominator → no change; same exclusions | No | — |
| BA3 | Forecast baseline | **Accepted November 5, 2026.** Base rate from the initiator's six-interaction history | No (addition) | — |
| BA4 | Analogy coverage | Four clean clusters; S7's analog per ME7 (accepted November 5, 2026 with ADR 0039) | No | — |
| SS1 | Minimum months | **Accepted November 5, 2026 (ADR 0038).** 12 for a confirmatory comparison; same sign without pipeline gas, for favorable and unfavorable results; 1.1(e) descriptive | No (addition) | 0038 |
| SS2 | Prospective checkpoints | **Dropped November 5, 2026 (ADR 0037 rejected).** Six months descriptive; from 12, C1 and C2 secondary with SS3's procedure at 95%; never confirmatory; snapshot rule for `gpt-6-luna` | No | 0037 |
| SS3 | Bootstrap for C1, C2 | **Accepted November 5, 2026 (ADR 0038).** Circular blocks of three, same months both sides, runs resampled, 10,000 replicates, empty replicates redrawn; for every version of C1 and C2; 1.4(b) applied to C2 | Yes, 1.6 procedure for these comparisons | 0038 |
