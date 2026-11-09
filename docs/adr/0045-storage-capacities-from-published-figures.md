# Storage capacities from published storage figures

**Date:** November 5, 2026. **Status:** Accepted (owner decision, November 7, 2026): every recommended value in [Parameters to choose](#parameters-to-choose); every storage figure is re-checked on its source page before it enters the capacity table. No engine code is written.
Settles the real-data values that ADR 0033 (accepted October 26, 2026; rulebook
A2) left to "the ADR 0031 data work": "set a capacity per country and commodity
from published storage figures where they exist ... and otherwise from days of
consumption. Each value needs a source in the data catalog." The mechanism is
unchanged: at round end, after consumption, stock above capacity is discarded
and recorded. Companions: ADRs 0041–0044.

Every choice this ADR cannot make for the owner is marked **Owner choice**, with
a recommendation. The full list is in [Parameters to choose](#parameters-to-choose).

## Sources searched

On November 5, 2026 a search of official and authoritative pages looked for a
storage-capacity figure for each of the 16 cells (four countries × crude, gas,
soybeans, wheat), with a consumption figure to express it in days of use. The
search note is [`docs/research/m6-storage-capacity-sources.md`](../research/m6-storage-capacity-sources.md)
(committed November 8, 2026); the figures below are as read there. Every figure must be checked again on its page
by a second reader before it is frozen. Rules followed:

- Pages published by December 31, 2024 and describing 2024 or earlier are
  preferred; TM1's text rule forbids post-2024 facts in anything this project
  builds into the engine.
- No 2025–2026 trade flow or by-origin value was read (TM6).
- A page that refused automated access (HTTP 403, a bot check, a certificate
  error) was not bypassed.

What was found:

- **A capacity figure on a page dated 2024 or earlier: 6 cells.** US crude,
  US gas, China gas, Russia gas (a record inventory used as a proxy), Iran gas
  and Iran wheat. All-grain capacity is also published for the United States
  and Russia, to be split between soybeans and wheat.
- **Stock levels only: the other grain cells.** USDA PSD ending stocks. No
  country publishes soybean-only or wheat-only capacity. The PSD file read
  was the October 2026 download, a post-2024 vintage of 2023/24 values.
- **Nothing usable: 2 cells, Russia and Iran crude.** Transneft's site failed
  (certificate error) and the only Iranian figure is a 2026 estimate derived
  from satellite data describing 2026 conditions. China's crude has only a
  2017 inventory.

## Decision 1: how a published figure becomes an engine capacity (owner choice)

Under ADR 0043's trade-stream construction the engine holds only traded
streams: an importer's purchases awaiting consumption and an exporter's
sell-only stock. National storage holds every barrel and tonne, most of it
domestic output consumed at home.

- **Days of use, applied to the traded flow (recommended).** For each cell,
  `d = published capacity ÷ published daily domestic use`, the days-of-use
  measure ADR 0033 already uses. The engine capacity is
  `d × (the cell's mean daily need plus sell amount)`, in the stock units of
  ADR 0041 (kb for crude, bcm for gas, kt for grains). For crude the flow is
  already a daily rate in kb/d; for gas and grains the daily flow is each
  month's volume divided by that month's days, averaged over the basis
  months (Decision 2). (Corrected November 8, 2026, PR #62 review: the
  accepted text divided a monthly mean by 30.4, which for crude, already in
  kb/d, gave a wrong unit. The rule, days of use times the traded flow, is
  unchanged.) The ratio carries over from the national system to the traded
  streams; the absolute quantity does not.
- **The absolute figure in real units.** Simple and literal, but it compares a
  national stock with a traded stream: China's 134.5 Mt of wheat stocks
  against imports of a few hundred kilotonnes a month would never bind, and
  Iran's 3.25 bcm of gas storage would be large next to its traded gas.
- **One multiplier for every cell** (ADR 0033's synthetic 3 × need). Rejected
  by ADR 0033 for real data.

## Decision 2: which flow the capacity is based on (owner choice)

- **A fixed flow: the cell's mean daily need plus sell amount over the 12
  months before the window's first warm-up month (recommended).** The capacity
  is fixed for the whole run and uses only data from before the window (2023-07
  to 2024-06 for the holdout run). Seasonal series do not swing it.
- The current round's flow, as ADR 0033 does for the synthetic world ("need at
  round end"). Under real data, US soybean exports fall to near zero in
  summer, so the capacity would fall with them and discard the stock the US
  holds for the autumn harvest season.

## Decision 3: grains (owner choice)

- **All-grain capacity split by each crop's share of stocks, where an
  all-grain figure is confirmed on a 2024-or-earlier page; otherwise ending
  stocks as a lower bound (recommended).** The United States (NASS, December 1,
  2023, on-farm plus off-farm) and Russia (Ministry of Agriculture via Interfax,
  February 14, 2024) have confirmed all-grain figures. China's "more than 700
  Mt" was seen only in a search snippet (the page answered HTTP 403) and Iran
  publishes wheat capacity directly. The split uses the same report's stocks
  by crop.
- Ending stocks for every grain cell: one source for all four countries, but a
  stock level understates capacity, by an unknown amount per country.
- Ending stocks times one multiplier: the multiplier would be a researcher
  choice.

**PSD vintage.** Replace the October 2026 PSD values with the WASDE edition
published in December 2024 or earlier (the Cornell ESMIS archive was not tried)
before freezing, so no post-2024 revision enters a capacity.

## Decision 4: cells with no usable figure (owner choice)

- **ADR 0033's rule, 90 days of use, labeled "default, no published figure"
  (recommended).** For Russia crude, Iran crude, and China crude (whose only
  official figure is a 2017 inventory of 37.73 Mt, about 19 days of 2023 crude
  runs, a lower bound on capacity, not a capacity). Ninety days is the rule the
  owner accepted for the synthetic world and the IEA's stockholding norm for
  importing members.
- Thirty days: tighter, closer to China's 2017 inventory, but no page supports
  it as a capacity.
- No limit for these cells: the storage rule would then not apply to the main
  oil exporters of the study.

**Not used:** the 2026 Iranian crude estimate (about 124 million barrels
implied by a 2026 analysis). It describes storage filling during the 2026
blockade, a test-period outcome, and its page is post-2024 (TM1). A 2026
snippet of China's crude storage is not used for the same reason.

## Proposed values

Days are computed as above; the "days" column is what the engine applies to
the traded flow. Figures are as read on November 5, 2026, to be rechecked.

| Country | Series | Published figure | Use (for days) | Days | Source and page date | Basis |
|---|---|---|---|---|---|---|
| US | crude | 1,398 million bbl: SPR authorized capacity 714 + commercial working capacity 683.7 (refinery 135.1 + tank and underground 548.6, March 31, 2024) | 2024 refinery input 16,225 kb/d | 86 | DOE SPR page (undated, long-standing figure); EIA working and shell storage capacity, May 31, 2024 | capacity |
| US | gas | 4,666 Bcf design working gas, November 2023 (demonstrated peak 4,203) | 2024 consumption 33,056 Bcf | 51 (46 at peak) | EIA underground storage capacity, archive 2024, April 30, 2024 | capacity |
| US | soybeans, wheat | All-grain capacity, on-farm 13,592 + off-farm 11,875.9 million bushels, December 1, 2023, split by stocks | PSD 2023/24 use: soybeans 65.36 Mt, wheat 30.18 Mt | computed at stage 2 | NASS Grain Stocks, January 12, 2024 | capacity, split |
| China | crude | 37.73 Mt inventory at nine bases, end of June 2017 (lower bound) | 2023 crude runs 734.78 Mt | **default 90** (19 by the inventory) | NBS statement relayed January 2018 (original page failed TLS); NBS, January 17, 2024 | default |
| China | gas | More than 30 bcm design working gas, 33 underground facilities, end of 2023 | 2023 apparent use 394.5 bcm | 28 | China Energy News (People's Daily group), June 17 and June 10, 2024 | capacity |
| China | soybeans | Ending stocks 43.31 Mt (2023/24) | 121.8 Mt | 130 | USDA PSD (vintage to replace) | lower bound |
| China | wheat | Ending stocks 134.52 Mt (2023/24); all-grain capacity not confirmed | 153.5 Mt | 320 | USDA PSD (vintage to replace) | lower bound |
| Russia | crude | none confirmed | — | **default 90** | Transneft page failed | default |
| Russia | gas | 72.66 bcm, Gazprom's record working-gas inventory at the start of the 2022/23 withdrawal (a capacity proxy) | needs a 2024-or-earlier page for domestic use | to confirm | Interfax, October 28, 2022 | proxy |
| Russia | soybeans, wheat | All-grain capacity more than 166 Mt, split by stocks; else ending stocks (soybeans 0.54 Mt, 30 days; wheat 11.69 Mt, 109 days) | PSD use: soybeans 6.57 Mt, wheat 39.0 Mt | computed at stage 2 | Interfax, February 14, 2024; USDA PSD | capacity, split |
| Iran | crude | none from 2024 or earlier | — | **default 90** | — | default |
| Iran | gas | 3.25 bcm, Sarajeh and Shourijeh D (NIGC) | needs a 2024-or-earlier page for domestic use (about 5 days on a post-2024 page) | to confirm | Trend, March 14, 2022 | capacity |
| Iran | soybeans | Ending stocks 0.43 Mt | 2.705 Mt | 58 | USDA PSD (vintage to replace) | lower bound |
| Iran | wheat | 21.41 Mt (18.01 long-term + 3.4 short-term silos) | 17.3 Mt | 452 | Government Trading Corporation via IRNA, reported November 7, 2022 | capacity |

Pipeline gas and LNG share one gas capacity per country (one physical storage
system): the limit applies to the sum of both series' stocks, and any discard is
split in proportion to each series' stock.

**Still to source before freezing:** Russia's and Iran's domestic gas use on a
2024-or-earlier page (the Energy Institute download answered HTTP 403); a
Transneft figure for Russian crude from an annual report dated 2024 or earlier;
China's all-grain capacity page; the December 2024 WASDE edition.

## Decision 5: one table for every window (owner choice)

- **One table, from pages dated December 2024 or earlier, used in the holdout,
  comparison and development windows (recommended).** Days of use change
  slowly, and several of the best pages (Russia gas, Iran wheat) are from late
  2022, after the comparison warm-up starts. Each window still bases the
  capacity on its own pre-window flow (Decision 2).
- A table per window, from pages dated before each window's warm-up: stricter,
  but the comparison window would lose Russia gas and Iran wheat to defaults.

## Holdout measures this touches

| Measure | Change |
|---|---|
| 1.0 Preconditions, stage 2 | The capacity table joins the items fixed before any holdout run (with the conversion factors), with its sources and sha256. It uses no score. |
| 1.1(a)–(g) | Definitions unchanged. Storage decides how long a seller can hold stock back and how far a buyer can stock up ahead of a measure, so it shapes simulated flows around events (1.1e, 1.1f), especially for Iran's crude under H1, H2 and H4. |
| 1.6 Re-anchored | Compatible: the standard one-month cover is set at round start and capacity applies at round end, after consumption. |
| Discards | ADR 0033's outcome measure, reported per country, series and month; under ADR 0043 Option A it is also the diagnostic of real supply that agents could not place. |

C1, C2 and every other definition are unchanged.

## Prompt size (rulebook E3)

As ADR 0033: one number per series in the country's own state (its capacity, in
real units), one line of round-end feedback for its own discards, and the
existing rule sentence. Gas shows one capacity for both gas series. No "units at
risk" figure.

## Parameters to choose

| Owner choice | Recommended | Alternatives |
|---|---|---|
| Conversion to the engine | Days of use × the cell's traded flow | Absolute published figure; one multiplier |
| Flow basis | Mean daily need plus sell amount, 12 months before the window | Current round's flow |
| Grains | All-grain capacity split by stocks where confirmed; ending stocks as lower bound otherwise | Ending stocks everywhere; ending stocks × multiplier |
| PSD vintage | December 2024 WASDE edition | October 2026 download |
| Cells without a figure | 90 days, labeled default | 30 days; no limit |
| US gas figure | Design capacity | Demonstrated peak |
| Gas series | One shared capacity, proportional discards | Separate capacities |
| Vintage of pages | One table from pages dated 2024 or earlier, every window | One table per window |
| Post-2024 estimates | Never used | — |

## Consequences

- The capacity table becomes a versioned data file with a source per cell,
  recorded by version and sha256 in every real-data run.
- Three cells (Russia, Iran and China crude) run on the default; the report
  states it as a limitation, since crude is the main oil series.
- Iran's gas (about 5 days) and China's gas (28 days) will bind quickly,
  as ADR 0033 expected for gas; US and Chinese grain will almost never bind.
- **API-free tests before any genuine run:** capacity from days and flow;
  shared gas capacity with proportional discards; discards conserve; no
  capacity from a post-2024 source; replay of older versions.
