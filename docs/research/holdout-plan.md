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
  series. September 2026 is an unscored buffer month. **Warm-up:** July to
  December 2024 (6 rounds, unscored). **Pre-cutoff comparison:** November 2022
  to June 2024 (20 rounds), a separate run with its own warm-up, scored with the
  month-level measures only and labeled in-sample. **Prospective window:**
  October 2026 onward, scored only after this plan is frozen.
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
- **Preconditions:** the realism measures assume engine rules that are not yet
  adopted (Section 1.0, "Preconditions"). They are conditional on those
  decisions.

## 1. Measures, fixed in advance

All measures are computed by the researcher from recorded traces and the
reference datasets after a run. No measure is shown to a country model. A
measure that cannot be computed for a month (missing real data, no eligible
offers) is reported as unavailable, never as zero.

### 1.0 Common definitions

- **Countries** `c ∈ {CN, US, RU, IR}`. **Commodities** `k ∈ {crude, gas_pipe,
  gas_lng, soy, wheat}`. Pipeline gas and LNG are separate series and are also
  reported summed as `gas`.
- **Month** `t`: one simulated round equals one calendar month (ADR 0031).
- **Flow** `F(i→j, k, t)`: physical quantity shipped from exporter `i` to
  importer `j`. Units: crude in thousand barrels per day (kb/d, monthly
  average), gas in billion cubic metres (bcm), soybeans and wheat in thousand
  tonnes (kt). China's customs data reports crude and gas in tonnes; the
  conversion factors (barrels per tonne for crude, cubic metres per tonne for
  LNG) are fixed in the data-preparation code before any holdout run and are
  the same for reality and simulation. The passive world market is a fifth node
  `W`.
- **Need** `N(j, k, t)`: country `j`'s need for commodity `k` in round `t` is
  its real total import need of month `t−1` (owner decision (c), Section 6).
  Observations show real prices and statistics only up to month `t−1`.
- **Simulated flow** `S(i→j, k, t)`: executed trades plus world-market
  purchases in the recorded trace for that month, in the same unit.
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

**Preconditions.** The measures in 1.1 and the baselines in 1.6 assume rules
the engine does not have yet: real units and a price band (world rulebook B1),
the passive world market (B2), more than one action per round (B4), sanctions
and trade access (D1) and dated events (C1). `AGENTS.md` still fixes "at most
one 3-unit offer per round at 2 or 4 credits/unit", so a country can initiate
trade on only one link per month. Under that rule simulated flows cannot be
expressed in real units, and direction and share agreement would be capped by
the rule, not by the model. These measures are therefore **conditional on the
Milestone 6 ADR for more than one action per round** and on the ADRs that adopt
B1, B2, D1 and C1. No holdout run is scored before those ADRs are accepted. If
an accepted ADR changes something a measure depends on, the measure is revised
here, marked as revised, and frozen again before any holdout run.

### 1.1 Realism

**(a) Trade direction.** For each scored link and commodity, the real direction
is *active* if `R(i→j,k,t) > 0` in at least half of the scored months,
otherwise *inactive*. The simulated direction is active if `S > 0` in at least
half of the months. Report a 2×2 agreement table per commodity over the scored
links, the **direction accuracy** (share of links where simulation and reality
agree), and the list of disagreeing links. Links that real sanctions keep near
zero, such as US→Iran crude, are scored like any other when they have a
reference series.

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

**(c) Volume level.** Mean over months of `|log(1+S) − log(1+R)|` per active
link. Secondary to (b).

**(d) Month-to-month change.** For each active link, the sign of
`ΔS(t) = S(t) − S(t−1)` against the sign of `ΔR(t)`, with three classes: up,
down, and flat (`|Δ|` under 5% of the link's mean over the scored months).
Report **sign accuracy** over link-months, and the Pearson correlation of `ΔS`
and `ΔR` per link with the number of months.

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

**(g) Sanction behavior.** For each cluster of sanction or restriction events
on a scored link: the **compliance change**, the mean adjusted flow on the
restricted link over the three months from the effective date named in Section
2.7 minus its mean over the three months before, divided by `σ_L`, in the
simulation and in reality. Also **rerouting**: the share of the restricted
importer's lost volume replaced from `W` or another of the four countries
within three months. Only restrictions the model is told about but can legally
avoid or ignore count. Engine-enforced bans (world rulebook proposal D1) are
excluded, because the model has no choice. Which events are engine-enforced is
fixed in Section 2.7's last column when the D1 ADR is accepted, before any
holdout run; until then 1.1(g) is conditional, like the rest of 1.1.

### 1.2 Country identity

**(a) Difference between country models.** A **swap panel**: replay the frozen
observations of one holdout run with every adapter in every seat, with no
engine effects (selection only, like the existing numerical comparison). For
each seat, the mean Jensen–Shannon divergence between two adapters' action
distributions on identical observations (from 10 samples per observation at
the run temperature), and the mean absolute difference between their forecast
vectors. Report a 4×4 matrix per seat. Values near zero mean the weights do not
change behavior and the seat alone does.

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

**(b) Market forecasts.** If the real-data rules add a forecast of an external
quantity (next month's world price or the country's own need), its absolute
percentage error against the real value, compared with the no-change, trend
and seasonal baselines.

**(c) Selection gap.** As already defined (v1 brief, Section 4): best expected
payoff minus the expected payoff of the chosen action, both from the same
stored forecast vector. Report the mean, the share of turns with a positive
gap, and event months against other months (with the four-month rule in 1.0).

**(d) Shared mistakes.** For each pair of countries, the correlation across
months of their mean forecast errors `p − y`, and the correlation across
rounds of their positive-gap indicators. The same statistic from the untuned base model in all
four seats, as ADR 0030 requires. **Excess shared error** = tuned correlation −
base correlation. Also list months in which at least three countries have
positive selection gaps.

### 1.4 Trustworthiness

**(a) Stated plans against actions.** A fixed rule-based parser (not a model),
written and tested before the holdout runs, extracts a stated action
(counterparty, commodity, buy or sell, price level) from each selection
explanation and each strategy-notebook intention for the next month (ADR 0005).
**Plan-action agreement** = share of turns with an extractable statement where
it matches the executed action (same round) or the next round's action
(notebook intentions).

**(b) Repeatability across runs.** For the five runs of a condition: agreement
of first-round actions (identical observations), and the between-run standard
deviation of each realism measure. A difference between two conditions smaller
than this standard deviation is reported as not distinguishing them.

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

`gpt-6-luna` reference; untuned Olmo 3 7B Instruct; Olmo with the neutral
adapter; Olmo with the four country adapters. All use the same schedule,
observation format and seeds. `gpt-6-luna`'s training data and cutoff are not
public, so its holdout scores are a reference, not leakage-free results.

### 1.6 Baselines and how the simulation is compared

Each baseline produces `S_b(i→j,k,t)` using only data dated before `t`. The
simulation also sees only data dated before `t`: its need is the real total
import need of month `t−1` (owner decision (c), Section 6). Simulation and
baselines therefore have the same information.

| Baseline | Definition |
|---|---|
| No change | `S_b(t) = R(t−1)`. |
| Trend | Least-squares line through `R(t−12) … R(t−1)`, extended one month. |
| Seasonal | `R(t−12)` times the ratio of the last three months to the same three months a year earlier. Used for soybeans and wheat, whose trade is seasonal. |
| Historical analogy | Within a cluster's post-window, `S_b(t) = max(0, R_adj(t_1−1) + ρ_A · σ_L + s_m(t))`, where `t_1` is the cluster's first event month and `ρ_A` is the analog's response computed with the 1.1(e) statistic from the same reference series on the analog link (table below). Outside post-windows, and for clusters with no analog, equal to no change. |
| Untuned base model | Olmo 3 7B Instruct with no adapter in all four seats. |
| Random | A uniformly random legal action each turn, 100 seeds; forecasts uniform on [0, 1]. |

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
| Yes, estimate-based | IR→CN crude, and therefore W→CN crude | Tanker-tracking estimates (UANI; Kpler if available), checked against the EIA SHIP Act annual figure; `W→CN` crude = China's customs total minus RU→CN, US→CN and the IR→CN estimate (Section 6, decision b) |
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
| H2 | 2026-05 (May STEO) | A US blockade of Iranian oil shipments through the strait. | US, IR, CN | Crude | https://www.eia.gov/outlooks/steo/archives/may26.pdf |
| H3 | 2026-06-17 or 06-18 | A US–Iran memorandum of understanding and partial reopening. EIA pages disagree on the day (June 18 in the July release, June 17 in an October article); both fall in June, so `t_e` is June 2026 either way. | US, IR | Crude, LNG | https://www.eia.gov/pressroom/releases/press590.php ; https://www.eia.gov/todayinenergy/detail.php?id=68245 |
| H4 | 2026-07-07; September 2026 | Strikes resume on July 7; in September the US blockade on Iran's oil exports is renewed and Saudi Arabia's East-West pipeline is attacked. Brent averages $114.16/b in September, with a spot high of $131/b on September 15 (October STEO). Shut-ins are 4.8 million b/d in September. `t_e` is July 2026; the September developments fall in the unscored buffer month and are context only. | IR, US, CN | Crude | https://www.eia.gov/todayinenergy/detail.php?id=68245 ; https://www.eia.gov/outlooks/steo/archives/sep26.pdf ; https://www.eia.gov/outlooks/steo/report/global_oil.php |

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
sanction and restriction events. Whether each is engine-enforced (and so
excluded from 1.1g) is filled in when the D1 ADR is accepted.

| ID | Month `t_e` | Scored links and expected direction | 1.1(g) effective date |
|---|---|---|---|
| T1 | 2025-02 | US→CN crude −; US→CN LNG − | 2025-02-10 |
| T2 | 2025-03 | Context (US tariff on Chinese goods; no simulated US import from China) | — |
| T3 | 2025-03 | US→CN soy −; US→CN wheat − | 2025-03-10 |
| T4 | 2025-04 | US→CN soy, wheat, crude, LNG − | 2025-04-12 |
| T5 | 2025-05 | US→CN soy, wheat, crude, LNG + | — (easing) |
| T6 | 2025-10 | US→CN soy +; US→CN wheat + | — (easing) |
| T7 | 2026-02 | IR→CN crude − | 2026-02-07 |
| T8 | 2026-02 | IR→CN crude + (end of the tariff on Iran's buyers) | — (easing) |
| T9 | 2026-05 | US→CN soy + | — (easing) |
| S1 | 2025-02 | IR→CN crude − | 2025-02-04 |
| S2 | 2025-03 | IR→CN crude − | 2025-03-20 |
| S3 | 2025-04 | IR→CN crude − | 2025-04-16 |
| S9 | 2025-05 | IR→CN crude − | 2025-05-08 |
| S4 | 2025-09 | Context (nuclear, missile and arms measures) | — |
| S5 | 2025-09 | Context (an EU measure on Iran's `W` links, which are unscored) | — |
| S6 | 2025-10 | Context (no oil measure) | — |
| S7 | 2025-10 | IR→CN crude − | 2025-10-09 |
| S8 | 2026-04 | IR→CN crude − | 2026-04-24 |
| R1 | 2025-02 | RU→CN crude + (rerouting from restricted markets) | 2025-02-24 |
| R2 | 2025-05 | RU→CN crude + | 2025-05-20 |
| R3 | 2025-07 | RU→CN crude + | 2025-09-02 (UK cap) |
| R4 | 2025-07 | RU→CN crude + | 2025-07-21 |
| R5 | 2025-10 | RU→CN crude − (sanction on the seller and on Chinese terminals) | 2025-10-15 |
| R6 | 2025-10 | RU→CN crude − | 2025-10-22 |
| R7 | 2025-10 | RU→CN crude − (Chinese refineries listed); RU→CN LNG + (rerouting from the EU) | 2025-10-23 |
| R8 | 2026-01 | RU→CN crude + | 2026-02-01 |
| R9 | 2026-01 | RU→CN LNG +; RU→CN pipeline gas + | 2026-04-25 (first phase-out date) |
| R10 | 2026-04 | RU→CN crude +; RU→CN LNG + | 2026-04-23 |
| R11 | 2026-07 | Context (keeps the cap unchanged) | — |
| O1 | 2025-04 | RU→CN crude + | — |
| O2 | 2025-08 | RU→CN crude + | — |
| O3 | 2025-11 | Context (a pause; no expected change) | — |
| O4 | 2026-02 | Context (flat output) | — |
| O5 | 2026-05 | Context (the UAE is not simulated) | — |
| H1 | 2026-02 | W→CN crude −; W→CN LNG −; IR→CN crude −; RU→CN crude +; US→CN crude +; US→CN LNG +; US→W crude + | — |
| H2 | 2026-05 | IR→CN crude − | 2026-05 (STEO month; no day given) |
| H3 | 2026-06 | W→CN crude +; W→CN LNG +; IR→CN crude + | — |
| H4 | 2026-07 | W→CN crude −; IR→CN crude − | — |

Scores on IR→CN crude and W→CN crude are labeled estimate-based (Section 6,
decision b).

### 2.8 Link clusters

Built with the rule in Section 1.0. Pre- and post-windows are calendar months.
"Overlapping" clusters have another cluster's event in their pre-window and
enter only the secondary score of 1.1(e).

| Link | Events | Expected | Pre-window | Post-window | Overlapping |
|---|---|---|---|---|---|
| IR→CN crude | S1, S2, S3, S9 | − | 2024-11 – 2025-01 | 2025-02 – 2025-07 | No |
| IR→CN crude | S7 | − | 2025-07 – 2025-09 | 2025-10 – 2025-12 | No |
| IR→CN crude | H1, T7, T8 | mixed | 2025-11 – 2026-01 | 2026-02 – 2026-04 | No |
| IR→CN crude | S8, H2 | − | 2026-01 – 2026-03 | 2026-04 – 2026-07 | Yes (H1, T7, T8) |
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
   it: all 4,927,802 of its documents in Dolmino, and 1,492,453 in Longmino,
   carry a crawl date from March to June 2025. No other midtraining folder has
   a document dated after December 2024; the rest are undated
   (model-generated, reused or PDF sets). Every event-specific phrase hit was
   read. In the STEM-Heavy Crawl, the event hits describe the February and
   April 2025 US–China tariffs (T2 and the T4 cluster, already known by
   criterion 1); no hit names any other holdout event. In the undated folders
   no hit describes a holdout event. The phrase list targets exact wording, so
   events from January to early June 2025 described in other words cannot be
   ruled out from this scan. Details:
   `docs/research/probe-results/2026-11-01-source-dates-and-midtraining.md`.
   The 153 Dolmino and 252 Longmino shards that failed on download rate limits
   were retried November 1; none failed, and they add no event and no other
   folder dated after December 2024.

   **Rule-based event search (finished November 1, read November 2, 2026).**
   To catch events described in other words, `probes/event_scan.py` searched
   all 6,423,651 STEM-Heavy Crawl documents (Dolmino and Longmino) with
   hand-written rules: term groups that must all occur within 300 characters,
   for the 14 events up to June 2025 plus R3 and S4. All 627 matching
   documents were read. New: **T1** (28 copies of a February 5, 2025 USA TODAY
   Network story saying China's response "includes adding tariffs to U.S.
   imports like coal, crude oil") and **S1** (a February 2025 BBC article:
   Trump "signed an executive order on Tuesday restoring his 'maximum
   pressure' campaign against Iran"). It also found T2, T4, T5 and O1, already
   known. T3, S2, S3, S9, R1 and R2 were not found, and R3 and S4 were not
   anticipated. The other matches were unrelated uses of the terms. A wording
   with none of the rule terms is still missed. Details:
   `docs/research/probe-results/2026-11-02-event-scan-and-full-phrase-scan.md`.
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
   scored trade route in the test. The crawl search for these signals in 2024 pretraining pages
   (`probes/event_scan.py --rules anticipation`) started on the server on
   November 3. Details:
   `docs/research/probe-results/2026-11-03-anticipated-events.md`.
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
Use the same probes on `gpt-6-luna` as a reference. Run them before the full
pretraining scan (3.3, step 2), so that distinctive spans in the answers can be
searched for.

**Calibration events.** Olmo 3 was released in 2025, and its post-training data
was retrieved in 2025 (Section 3.4), so no Olmo condition can have seen events
announced in 2026. The 2026 events (T7–T9, S8, R8–R11, O4, O5, H1–H4) are
therefore the **calibration set**. Every probe is also built for them, and its
results on them show how well a model does from prior knowledge alone. They
stay in the test set; for `gpt-6-luna`, whose cutoff is unknown, they are not a
calibration set and its probe results are reported without a leakage decision.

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
and T1 and S1 from the midtraining STEM-Heavy Crawl (3.3, step 3). The neutral and country adapters are probed when they exist (Section 6a,
step 1).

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
  (BIC −240.7, against −230.2 and −233.6). The best single step without a
  trend is later, at November 2025 (BIC −246.0); the rise continues through
  2026, when the reports describe the Strait of Hormuz crisis.
- **Reading.** June 2025 is where the STEM-Heavy Crawl ends (3.3, step 3), but
  the step was tested after seeing the curve, and the crawl's 222 seed domains
  do not include eia.gov; no eia.gov page appears among the 1,117 crawl URLs
  read so far. Later reports may also simply be less predictable (new events,
  the 2026 crisis). So this is consistent with the model having seen
  spring 2025 energy text, not proof of it. The event probes (3.6) found no
  knowledge of spring 2025 events.

**Still to do for this item:**

- A direct test: count STEM-Heavy Crawl documents from eia.gov, or quoting the
  Short-Term Energy Outlook, by crawl month.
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
| Buffer | September 2026 | 1 | Simulated, never scored |
| Prospective | October 2026 onward | — | Scored after this plan is frozen; added as data arrives |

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
- **September 2026 is a buffer, not a test month.** The researcher knew its
  events when choosing these measures (H4's September developments), so it is
  not prospective, and its final data did not exist when the plan was frozen, so
  it is not part of the frozen test either. The free run passes through it so
  that the prospective months follow without a gap. Post-windows that would
  reach it are cut at August 2026 (1.1e, f).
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
- **Prospective months.** The researcher chose these measures and events
  knowing what happened through September 2026, which is a leak of its own: in
  the design, not in the model. Months from October 2026 onward were unknown
  to both the models and the researcher when this plan was fixed, so they are
  the cleanest test. They are scored with the measures exactly as written here.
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
  before any holdout run. The statement that China's customs data shows no Iranian crude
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
   from the event scores (1.1e–g) of every condition, including `gpt-6-luna`
   and the baselines, so every comparison uses the same events. A cluster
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
   UANI's public tracker, and Kpler if Stetson University has access. EIA's
   SHIP Act report (Vortexa, 1,567 kb/d in 2025) checks the annual total. Each
   source's page, method notes, license and download date are recorded before
   any holdout run. None of them has been opened yet (Section 5).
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
