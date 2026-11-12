# Four-commodity trade tables: sources, coverage and gaps

Monthly flows of crude oil (HS 2709), LNG (271111), pipeline gas (271121), soybeans
(1201) and wheat (1001) among China, the US, Russia, Iran and the rest of the world,
built by `tradeflows/commodities/` (rules and columns in
[`tradeflows/README.md`](../../tradeflows/README.md#four-commodities)). Snapshot
`2026-11-07` (342 files): the 318 files of snapshot `2026-11-06` (downloaded November
5–6, 2026 US time), copied with their sidecars, plus 21 Comtrade partner-mirror files and
three OPEC bulletins downloaded on November 7 on the Stetson server. Every URL below was
opened on those days. Raw files and tables are outside git under
`~/sovereign-agents-data/` (on the Mac and on the Stetson server; both snapshots'
hashes were checked on both machines).

- `by_origin_monthly.csv`: January 2010 to December 2024, 36,000 rows.
- `totals_monthly.csv`: January 2010 to August 2026, 8,000 rows; from January 2025
  totals only.

## Blindness (holdout plan TM6)

No trade value split by partner was downloaded by this code for any month from January
2025. Every 2025–2026 request is a world total: Comtrade `partnerCode=0` for the US,
GACC table (14) for China, EIA's US totals, PSD's Imports and Exports attributes. The
partner mirrors stop at 2024, and the OPEC bulletins at the 2025 edition, whose last
data year is 2024 (its text mentions no later year). The code refuses anything else,
both before a request and when a file is read (README, "Blindness"). The Energy
Institute's Statistical Review was not downloaded: its 2026 edition holds 2025 trade
movements by origin.

**One lapse while choosing sources, before any of this code existed.** On November 5,
while probing USDA PSD, a session downloaded USDA's bulk file `psd_grains_pulses_csv.zip`
(the October 2026 release) to a scratch folder outside the project. Among its attributes
is "TY Imp. from U.S.": each country's imports from the US by trade year, for the grains
in the file, wheat among them. As USDA's current release the file very likely holds
2025/26, so it very likely held by-origin values for the test window on the scored
US→China wheat link; this was not checked, because only the file's attribute names were
listed. No value of any attribute was printed or read, and the file was deleted. The
same session downloaded USDA's October 2026 grain circular (PDF) and searched it for its
marketing-year notes; the matched text included a sentence on Russia's 2026/27 wheat
exports to the Middle East and North Africa (falling, in that session's record; a
region, with no country or China figure; Russia→Iran wheat is unscored, holdout plan
1.7). It was deleted too. Both are recorded in the holdout plan under TM6 as a proposal
for the owner, who has not decided. The snapshot and the tables use PSD's query
endpoint with total attributes only.

The 2025–2026 totals themselves (China's monthly imports per commodity from GACC, US
totals, PSD marketing-year totals) were read while checking the build. They are not
by origin.

## Sources used

| Source | What it gives | Access | Coverage used |
|---|---|---|---|
| UN Comtrade public API `preview` (monthly `C/M/HS`, annual `C/A/HS`) | Each country's own records with each other and with the world (partner 0): net weight (kg), barrels (US crude), value | No key; one period and at most 500 records per call; a rolling quota (HTTP 403 "Quota Exceeded" after about 130 calls; the downloader waits and retries) | Monthly 2010-01 to 2024-12; annual 2010 to 2024; US world totals 2025-01 to 2026-08 |
| Comtrade `getDA` (monthly and annual) | Filed periods, which separate zero from missing | No key | China monthly: 2010-01 to 2012-09 and 2016-01 to 2024-12 (**none Oct 2012 – Dec 2015**); US: every month to 2026-08; Russia: 2013-01 to 2021-12; Iran: 2010-01 to 2010-03 only. Annual: Russia to 2021; Iran 2010, 2011, 2013–2023 |
| The comparator session's snapshot `chn_imports_by_origin_201710_202204/2026-11-05` | China's monthly imports from Russia, the US, Iran and the world, all five codes, Oct 2017 – Apr 2022 | Read only; each file checked against its sidecar and that snapshot's manifest | 55 months; not downloaded again |
| GACC monthly bulletin, table (14) "Major Import Commodities in Quantity and Value" (`english.customs.gov.cn/statics/report/monthly2025.html`, `monthly.html`) | China's total imports per commodity: crude, LNG and pipeline gas separately, soybeans, "wheat and wheat flour"; 10,000 t and US$1,000 | Open pages; January is published separately (without year-to-date columns in 2026) | 2025-01 to 2026-08 |
| JODI-Oil World Database, primary annual CSVs | Crude-oil total imports and exports (TOTIMPSB, TOTEXPSB), kt and kbbl | No key | 2010–2015 only: China's 39-month Comtrade gap, and Russia and Iran |
| EIA natural gas history pages N9133US2, N9132US2, N9103US2, N9102US2 | US LNG and pipeline-gas exports and imports, million cubic feet | No key; totals only | 2010-01 to 2026-08 |
| USDA PSD Online: `PSDOnlineApi/api/query/RunQuery` (POST, attributes 57 Imports and 88 Exports) and `downloadableData/GetAvailabilityByCommodity` | Local marketing-year imports and exports of wheat and soybeans, 1,000 t; each country's marketing-year months | No key | Marketing years 2009 to 2026 |
| OPEC Annual Statistical Bulletin, editions 2015, 2020 and 2025 (`www.opec.org/assets/assetdb/asb-<edition>.pdf`; the bulletin's site `asb.opec.org` refuses scripted access, the PDFs do not) | Annual crude-oil exports and imports by country (1,000 b/d; tables 5.2/5.3 and 5.6) and natural-gas exports and imports by country (million standard cubic metres, pipeline gas and LNG together; tables 8.4–8.5 and 9.3–9.5), with rows for Russia and IR Iran | Open PDFs; sha256 pinned in `sources.OPEC_ASB_SHA256`; figures transcribed by hand into `sources.OPEC_ASB` with table and page | Russia and Iran, 2010–2024, only for years the other sources lack (below) |
| UN Comtrade partner mirrors (`preview`, annual, no reporter, partner Russia or Iran, HS 2709, 271111, 271121) | Every other reporter's records with that country, summed per code and flow | No key; one call per country and year | Russia 2019–2024, Iran 2010–2024 |
| Canada Energy Regulator, [Energy conversion tables](https://apps.cer-rec.gc.ca/Conversion/conversion-tables.aspx) | Tonnes of LNG per cubic metre of gas (7.2487 × 10⁻⁴), cubic metres per cubic foot (0.028317) | Open page | Read at every build |
| UN Energy Statistics Yearbook 2023, Table II | 7.32 barrels per tonne of crude | Open PDF | as in the crude slice |

PSD's local marketing years, from its availability endpoint: soybeans start in
October (China, Iran) and September (Russia, the US); wheat in July (China, Russia),
April (Iran) and June (the US).

Not used: the US Census API (needs a key), China's customs query system
(`stats.customs.gov.cn`, refuses automated access), JODI-Gas (its public CSV,
`jodi_gas_csv_beta.zip`, stops in 2018), the Energy Institute's conversion factors
(HTTP 403) and its Statistical Review (TM6, above). Not tried for the Russia and Iran
gaps: EIA's international data, the IEA's free tables, GIIGNL's annual LNG reports, and
Russian or Iranian official statistics (the bulletin and the mirrors covered the gaps
they could; each of these would be a second source to compare).

## Coverage, January 2010 – December 2024

Months by method for each importer's rows (180 months each). `mo` monthly record, `uv`
monthly record with tonnes at the annual unit value, `an` annual spread, `jo` JODI,
`opec` OPEC bulletin, `eia` EIA, `psd` PSD spread, `der` derived, `m` missing.

| Commodity | Importer | from China | from the US | from Russia | from Iran | World total |
|---|---|---|---|---|---|---|
| crude | China | — | mo176 uv4 | mo177 an3 | mo141 an39 | mo135 uv6 jo39 |
| crude | US | mo163 uv17 | — | mo110 uv70 | mo180 | mo108 uv72 |
| crude | Russia | mo177 an3 | mo180 | — | mo111 an57 m12 | mo106 uv2 jo36 opec36 |
| crude | Iran | mo141 an39 | mo180 | mo111 an57 m12 | — | mo3 an98 jo66 m13 |
| LNG | China | — | mo175 uv5 | mo177 an3 | mo141 an39 | mo141 an39 |
| LNG | US | mo179 uv1 | — | mo180 | mo180 | eia180 |
| pipeline gas | China | — | mo180 | mo177 an3 | mo141 an39 | mo135 uv4 an41 |
| pipeline gas | US | mo180 | — | mo180 | mo180 | eia180 |
| soybeans | China | — | mo143 uv37 | mo177 an3 | mo141 an39 | mo140 uv1 an39 |
| soybeans | Iran | mo141 an39 | mo178 uv2 | mo111 an57 m12 | — | mo3 an153 psd24 |
| wheat | China | — | mo145 uv35 | mo177 an3 | mo141 an39 | mo140 uv1 an39 |
| wheat | Iran | mo141 an39 | mo177 uv3 | mo111 an57 m12 | — | mo3 an153 psd24 |

Every link into China has a value for all 180 months. The full per-row breakdown, and
every missing span, is in `summary.json`. Missing cells to December 2024: 14 of the
7,200 totals cells (626 before the November 7 fills) and 496 of the 36,000 by-origin
rows (1,588 before).

### Russia's and Iran's energy totals (November 7 fills)

By year, 2010–2024. "Own" is the country's own Comtrade record (monthly or annual),
"OPEC" the bulletin's figure, "OPEC − LNG" the bulletin's gas figure minus the LNG
named in the rule (README, rule 4), "mirror" the partners' records.

| Total | Source by year |
|---|---|
| Russia crude exports | JODI 2010–2012; own monthly 2013–2021; **OPEC 2022–2024** (4,780; 4,586; 4,524 kb/d) |
| Russia crude imports | JODI 2010–2012; own monthly 2013–2021; **OPEC 2022–2024: zero** |
| Russia LNG exports | own annual 2010–2012; own monthly 2013–2021; **mirror 2022–2024** (30.6; 29.3; 31.2 Mt; dollar values are the partners' CIF, against Russia's FOB to 2021) |
| Russia LNG imports | own 2010–2021; **mirror 2022–2024** (0.23 Mt from Cameroon in 2022; none in 2023–2024) |
| Russia pipeline-gas exports | own annual 2010–2011, 2013–2015; **OPEC − LNG 2012** (the own annual value kept) **and 2016–2024** (193.7 bcm in 2012; 193.1, 214.3, 225.9, 220.9, 195.1, 204.2, 126.4, 96.7, 115.9 bcm in 2016–2024; 2022–2024 are upper bounds, below) |
| Russia pipeline-gas imports | own annual 2010–2011, 2013–2015; **OPEC − LNG 2012 and 2016–2024** (33.8 bcm in 2012; 15.9, 18.2, 15.0, 14.7, 8.6, 13.1, 8.0, 9.2, 11.0 bcm in 2016–2024) |
| Iran crude exports | JODI 2010, 2012–2015 (2012-06 missing); own annual 2011, 2016–2018, 2022–2023; **OPEC 2019–2021** (651; 404; 763 kb/d; Iran's own value-only annual records kept for the dollars) **and 2024** (1,566 kb/d) |
| Iran crude imports | JODI or own records 2010–2023, all zero; **2012-06 and 2024 missing** |
| Iran LNG exports and imports | own annual 2010–2011, 2013–2023 (exports contradicted, below); **mirror 2012 and 2024** (under 0.1 kt; imports zero) |
| Iran pipeline-gas exports | **OPEC − LNG 2010–2017 and 2019–2024** (8.4–18.8 bcm a year; the LNG subtracted is the mirror's, under 54 kt); own annual 2018 (below) |
| Iran pipeline-gas imports | own annual 2010–2011, 2013–2023 (below); **OPEC 2012** (6.72 bcm) **and 2024** (zero) |

The fills are whole years spread evenly, so their months carry no seasonal shape, and
OPEC's figures carry no dollar value (except where a value-only record was kept).

**Checks of the bulletin against the overlapping years.**

- Russia's crude exports, own records against OPEC: +0.1% (2015), +0.3%, +0.2%, +0.3%
  (2016–2018), +2.8% (2019), +3.5% (2020), +3.0% (2021). The 2022 fill follows on
  without a break.
- Iran's crude exports: own records +1.1% and +1.0% above OPEC in 2022 and 2023, but
  +16%, +21% and +11% in 2016–2018; JODI's 2013–2015 totals are 24–36% above OPEC.
- Russia's LNG mirror against Russia's own LNG export records: 74% (2019), 82% (2020),
  103% (2021). The 2022–2024 mirror is therefore probably low.
- Russia's pipeline gas 2021: OPEC 244.31 bcm minus Russia's own LNG 40.11 bcm gives
  204.2 bcm.
- Partner mirrors that were **not** used, and why: Russia's pipeline-gas mirror is
  38–48% of OPEC − LNG in 2019–2024 (Turkey and Belarus are not among its reporters in
  2022 or 2024); Iran's crude mirror is 4.0 Mt in 2020 and 0 in 2024, against OPEC's 20
  and 78 Mt (China's customs record almost no Iranian crude after 2021; press reports
  attribute this to relabeling, holdout plan Section 5).

**China's gap, October 2012 – December 2015 (39 months).** China filed no monthly
data to Comtrade. Its imports from the US and Russia use the exporter's monthly record
(`mirror`; Russia's from 2013), its imports from Iran its annual record spread over the
months, and its crude world total JODI's monthly figure (`reported`, no dollar value).
Its other world totals are its annual record spread over the months. The holdout
plan's seasonal terms use 2015–2024 (1.0), so 2015 rests on these fills.

**Checks against published figures** (2024): China's crude imports 553.2 Mt, from
Russia 108.47 Mt (the crude slice's figure exactly), soybeans 105.0 Mt, LNG 76.6 Mt;
US crude exports 1.50 billion barrels and LNG exports 123.7 bcm (EIA). US crude
exports in 2019, 1.09 billion barrels.

## Missing and quality flags

**Missing world totals to 2024** (14 cells; November 6: 626):

- Iran's crude exports and imports, June 2012. JODI gives the other eleven months; the
  OPEC bulletin's 2012 figure (2,102 kb/d, about 105 Mt) minus JODI's eleven months
  (88.3 Mt) would put 16.8 Mt in June, twice any JODI month, so the two sources
  disagree and the month is left missing (the bulletin fills whole years only).
- Iran's crude imports, 2024: the bulletin has no row for Iran in its crude-imports
  table, and the partner mirror is not used for crude (above). Iran filed zero crude
  imports in every year 2010–2023.

**Missing bilateral rows:** Russia–Iran in both directions for 2024, every commodity
(neither country filed monthly, and Iran's last annual filing is 2023; no other source
gives the pair by country), and therefore Russia's and Iran's `ROW` rows for 2024, and
Iran's crude `ROW` rows in June 2012.

**Flags for the owner.** *Decided November 12, 2026: every proposal below is accepted,
PSD option (c) and China's wheat option (b)
(`docs/research/stage2-owner-decisions.md`, B1). The rows change when the tables are
rebuilt; until then they stay as they are.* The bulletin and the mirrors contradict
some of the countries' own records that fill other years:

- **Iran's LNG exports.** Iran's own annual records of HS 271111 give 7.9–25.4 Mt a
  year in 2016–2018 and 2021–2023, while every partner together recorded at most 54 kt
  of LNG from Iran in a year. They are probably another product or pipeline gas
  recorded under 271111. Adding Iran's LNG and pipeline-gas exports would count the gas
  twice in those years. Proposal: replace Iran's LNG rows with the partner mirror in
  every year.
- **Iran's pipeline-gas imports**, 2010–2011 and 2013–2023, are Iran's own records,
  under 50 t a year, while the bulletin gives 7.2, 11.7, 5.3, 4.4, 9.0, 9.2, 4.7,
  6.0 and 1.0 bcm for 2010–2011 and 2013–2019 (zero or near zero from 2020).
  Proposal: the bulletin for every year, as in 2012 and 2024.
- **Iran's pipeline-gas exports, 2018**: Iran's own annual record, 40 t, against the
  bulletin's 12.3 bcm.
- **Russia's pipeline gas, 2010–2011 and 2013–2015**, from Russia's own annual records:
  exports 126.1, 246.4, 185.9, 118.5 and 118.3 bcm against the bulletin's 213.9,
  212.9, 206.5, 182.5 and 184.5 bcm minus LNG; imports 0.5, 0.6, 0.5, 10.3 and 0.5 bcm
  against 34.4, 33.1, 28.0, 29.1 and 18.0 bcm. The series therefore jumps at 2012 and
  2016, where the bulletin takes over. Proposal: the bulletin for 2010–2015 too.

Two more flags come from the method rather than a contradiction:

- **PSD months to December 2024 from a marketing year that ends in 2025.** The PSD
  fill spreads a whole marketing year, so its 2024 months carry part of a 2024/25 total
  that includes 2025 trade: Russia's wheat 2024-07 to 2024-12, its soybeans 2024-09 to
  2024-12, Iran's soybeans 2024-10 to 2024-12 and its wheat 2024-04 to 2024-12, both
  flows (44 `WLD` rows, and the same totals rows). These are world totals, not by
  origin, so TM6's rule holds, but a model fitted on 2010–2024 sees them. Each row's
  note says so. Options: (a) keep and note (now); (b) leave those months missing;
  (c) spread the last complete marketing year (2023/24) instead. **Decided: (c).**
- **China's wheat from 2025.** GACC's table (14) has only "Wheat and wheat flour" (HS
  1001 and 1101); to 2024 China's wheat is HS 1001 without flour. The series changes
  definition at the first holdout month. The flour share was not measured (China's
  HS 1101 imports were not downloaded). Each 2025–2026 row's note says so. Options:
  (a) keep and note (now); (b) download China's HS 1101 world totals for 2010–2024
  (allowed: before 2025, and totals) and add them to the earlier months so both
  periods include flour. **Decided: (b).**

### Review fixes, November 8

An xhigh review of PR #66 found these; each is fixed and tested, and the
`2026-11-07` tables were rebuilt from commit `45f4ea5` (a git checkout, so the
manifest names it):

- **Weights in `altQty`.** The four-commodity reader took the weight only from `netWgt`
  or `qty`; it now uses the crude slice's `sources.net_kg` (also `altQty` in kg),
  shared rather than copied, in the partner mirrors too. China's pipeline-gas exports
  gain volumes for 2022-11, 2024-03 and 2024-04 (307.6, 209.6 and 310.4 kt), China's
  December 2018 LNG imports are its reported 6.235 Mt (was 7.087 Mt at the annual
  unit value), and Iran's tiny LNG imports in 2015 and 2019 gain volumes. Their
  `ROW` rows change with them.
- **EIA over a Comtrade zero.** US LNG imports in 2025-10 (EIA 5.5 million m³,
  Comtrade no record) had a $0 `reported` value; the value is now blank.
- **Filed periods without downloaded records.** A filed period is a zero only where
  that reporter's records were downloaded, so China's 2025 filings, once Comtrade
  lists them, cannot become zeros ahead of GACC. No row changed (China lists no 2025
  month yet).
- **Build-time guards.** The build refuses an OPEC edition after 2025 and any GACC
  file that is not an index page or table (14), as the blindness rule says; a snapshot
  that lacks a newer source fails with a build error, not a `KeyError`. Partner mirrors
  refuse group reporters (World, EU): none is present (490, "Other Asia, nes", is
  Taiwan). Re-exports through a hub that files them under the origin cannot be told
  apart; Russia's 2021 mirror at 103% of its own exports may include some.
- **Labels.** Russia's 2022–2024 LNG mirror rows note that their dollars are the
  partners' CIF, not Russia's FOB (partners give FOB in 0–2 of 18–24 records, so FOB
  cannot be used). Pipeline gas computed as OPEC's total minus the partners' LNG is
  noted as an upper bound: if partners covered 74–103% of Russia's LNG in 2022–2024 as
  in 2019–2021, Russia's pipeline exports are overstated by up to about 15 bcm a year
  (−1 to +15 bcm).

Every other number is unchanged; 412 totals rows and 392 by-origin rows changed only
their notes.

**Not read as zero.** A filed period without a record is a zero, except for products
a country's filing omits (`OMITTED` in `resolve.py`, with the evidence): Russia's
pipeline gas, Iran's pipeline-gas exports and its 2010 crude exports, and China's
pipeline gas in 2010-01 and 2012-05.

**Comtrade's US weights for gas are wrong.** US LNG records imply about $640 per ton in
2024 and US pipeline-gas exports about 14 bcm (EIA: 95 bcm). The US world-total gas
rows therefore take EIA's volume (cubic metres `reported`, tonnes `estimated`) and keep
Comtrade's dollar value. US bilateral gas rows still carry Comtrade's US weights where
the US record is used (US imports of Russian LNG, US exports to China in China's gap);
they are small. US soybean and wheat weights are plausible ($357–487 and $224–267 per
ton). US crude uses the records' barrels, as in the crude slice.

**US monthly records for 2010–2015 have no quantities** (value only). Their tonnes are
the month's value at the US's annual unit value for that year (`monthly_unit_value`,
`estimated`): 70–85 months of each US world total and of some US links.

**China's pipeline gas in Comtrade is partly not monthly data.** In 2018–2020 every
month of a year repeats one amount (2019: 3.64 Mt and $1.161 billion each month), and
the weights are flagged estimated by Comtrade; such rows are labeled `estimated`. The
2022 weights imply about $1,350 per ton. China's pipeline world total from Comtrade
for 2024 is about 58 bcm at the table's factor. Plan
TM2 check 4 (the series break between Comtrade and the bulletin) should look at this
series first. Russia→China pipeline gas is zero in December 2019, the month the line
opened, because China's filing has no record for Russia that month.

**Rest of the world.** 161 derived rows had a negative difference set to 0 (`estimated`,
raw difference in the note), mostly where a partner's mirror exceeds a reporter's
total (Russia's soybean exports, China's wheat exports, Iran's wheat imports). China's
crude `ROW` row excludes Iran; ADR 0039's "W including Iran" is `ROW` plus the `IRN`
row.

## Totals, January 2025 – August 2026

| Country | Imports | Exports |
|---|---|---|
| China | GACC table (14), every commodity, `reported` (wheat includes wheat flour: a definition break, flagged below) | wheat and soybeans from PSD (`estimated`); crude, LNG, pipeline gas **missing** |
| US | Comtrade world totals (crude, soybeans, wheat); EIA (LNG, pipeline gas) | same |
| Russia | wheat and soybeans from PSD; energy **missing** | same |
| Iran | wheat and soybeans from PSD; energy **missing** | same |

300 of the 800 totals cells from 2025 (37.5%) are missing: China's energy exports and
Russia's and Iran's energy trade (unchanged by the November 7 fills). OPEC's 2026
bulletin would give Russia's and Iran's 2025 totals, but it also holds 2025 crude
exports by destination, so it cannot be downloaded before stage 3 (TM6). China's
energy imports, the largest of the four countries' (553.2 Mt of crude and 76.6 Mt of
LNG in 2024), come from GACC in every month; it exports almost none of these, so the
engine's need for China is complete. Russia's and Iran's energy exports
have no official monthly source; that is a limitation for the world market, not for
any scored link. PSD's 2025/26 and 2026/27 figures are USDA's estimates and
forecasts as of its October 2026 release, spread evenly over each marketing year.

## Conversion factors (to be frozen at TM6 stage 2)

*Superseded as the record of these factors by
[`conversion-factors-sources.md`](conversion-factors-sources.md) (November 9, 2026,
proposed): the crude factor's source of record is the 2021 Yearbook (the 2023 edition's
PDF dates from December 2025, after the cutoff; same value), and the gas energy
factor for ADR 0041 is added. The values below are unchanged.*

| Factor | Value | Source (saved in the snapshot) |
|---|---|---|
| Barrels per ton of crude | 7.32 | UN Energy Statistics Yearbook 2023, Table II (biased low for light crudes; README, World prices) |
| Cubic metres of gas per ton (LNG and pipeline gas) | 1,379.5 (= 1 / 7.2487 × 10⁻⁴) | Canada Energy Regulator, LNG section; m³ at 15 °C and 101.325 kPa; "approximations only" |
| Cubic metres per cubic foot | 0.028317 | Canada Energy Regulator, volume section (EIA's MMcf) |
| GACC units | 10,000 t; US$1,000 | the table's own unit cells |
| PSD units | 1,000 t | the query result's unit column |

The plan's units follow: kb/d = barrels / days in the month / 1,000; bcm = m³ / 10⁹;
kt = tons / 1,000.

## Next steps

- TM2 check 4: compare 2024 by series between Comtrade and the GACC bulletin (China's
  pipeline gas first). The bulletin's 2024 pages were not downloaded here.
- The engine still needs Russia's and Iran's energy trade from 2025. *Owner, November
  12, 2026 (B2):* world totals only from unofficial sources, labeled estimates, each
  checked first to show no by-destination figure; where none is clean, the series
  repeats its 2024 monthly pattern, labeled a stand-in. To 2024 it is filled from the
  OPEC bulletin and the partner mirrors. *Applied November 12, 2026:* `tradeflows/energy_fill.py`; record
  [`b2-russia-iran-energy-totals-sources.md`](b2-russia-iran-energy-totals-sources.md).
- Rebuild the tables with the owner's choices on the six flags above (November 12,
  2026, B1).
- Starting states (stocks, production) are not in these tables.
