# Milestone 5, first slice: crude oil among China, Russia and the US, 2024

Monthly crude oil (HS 2709) flows among China, Russia and the United States for
January to December 2024, built by the `tradeflows` package (rules and columns in
[`tradeflows/README.md`](../../tradeflows/README.md)). Snapshot `2026-11-01`; every
URL below was opened and checked on November 1, 2026. Raw files and the built table
are outside git under `~/sovereign-agents-data/`.

## Sources used

| Source | What it gives this slice | Access | Coverage checked |
|---|---|---|---|
| UN Comtrade public API, `preview` endpoint: `https://comtradeapi.un.org/public/v1/preview/C/M/HS?reporterCode=156,842,643&partnerCode=156,842,643&cmdCode=2709&flowCode=M,X&period=YYYYMM` | Each country's own monthly record: net weight (kg), barrels, value (CIF for imports, FOB for exports) | No key; at most 500 records and one period per call (Comtrade's error text says so; the 500-record limit is in the [comtradeapicall README](https://github.com/uncomtrade/comtradeapicall)) | 3 to 4 records a month, far below the limit |
| UN Comtrade `getDA` (data availability): `https://comtradeapi.un.org/public/v1/getDA/C/M/HS?reporterCode=<M49>` | Which months each country filed, which separates zero from missing | No key | China: every 2024 month (released June 2025). US: every 2024 month (released April 2024 to February 2025; data to August 2026). Russia: last monthly period **December 2021** |
| UN Comtrade reference files `partnerAreas.json`, `QuantityUnits.json` (`https://comtradeapi.un.org/files/v1/app/reference/`) | M49-to-ISO3 codes (156 CHN, 643 RUS, 842 USA) and unit codes (8 kg, 19 barrels), checked at every build | No key | — |
| EIA petroleum history pages: [US exports to China of crude oil](https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=MCREXCH1&f=M) (MCREXCH1) and [US imports from Russia of crude oil](https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=MCRIM_NUS-NRS_1&f=M) (MCRIM_NUS-NRS_1), thousand barrels | Cross-check of the US records only (`eia_check.csv`); not used in the table | No key | MCREXCH1: 2024 complete except a blank August (EIA: "no data reported"); release of October 30, 2026. MCRIM_NUS-NRS_1 ends in 2023: no 2024 values |
| [UN Energy Statistics Yearbook 2023, Table II](https://unstats.un.org/unsd/energystats/pubs/yearbook/2023/09ii.pdf) | The conversion factor: 7.32 barrels per metric ton of conventional crude oil (average specific gravity) | Open PDF | — |

The Energy Institute's Statistical Review uses 7.33; its current PDF could not be
opened from here (only secondary copies were found), so the UN figure, which could
be checked at the publisher, is used. Both are world averages; the table's own
records show the spread (below).

## What the 2024 table shows

Annual sums of the resolved table (the importer's record, so China's for every flow
into China):

| Link | Months with trade | Tonnes | Barrels | US dollars | Record used |
|---|---:|---:|---:|---:|---|
| RUS→CHN | 12 | 108.47 million | 802.9 million | 62.59 billion (CIF) | China's imports (mirror for Russia's rows) |
| USA→CHN | 12 | 9.64 million | 71.4 million | 6.02 billion (CIF) | China's imports; the US export records (79.3 million barrels, $6.16 billion FOB) are kept as `other_*` |
| RUS→USA | 0 (zero) | 0 | 0 | 0 | US imports: filed, no record |
| USA→RUS, CHN→RUS, CHN→USA | 0 (zero) | 0 | 0 | 0 | the filing country's records (China's or the US's); Russia filed nothing |

No row is `missing`: every link has at least one country that filed each month.
Of the 144 rows, 48 carry trade (24 `reported`, 24 `mirror`) and 96 are zeros
(48 `reported`, 48 `mirror`). Every non-zero record carried both tonnes and barrels,
so no volume needed conversion and nothing is `estimated` in 2024. China's 108.47
million tonnes from Russia matches the total commonly cited for China's 2024 customs
data (about 108.5 million tonnes); the GACC release itself was not opened (see gaps).

**The two US→CHN records disagree month by month.** China's monthly imports from the
US range from 3.0 to 9.1 million barrels, the US's recorded exports to China from 0
(August) to 11.3 million. Most of the gap is timing (a cargo loaded in one month
arrives one to two months later), plus the US year total being 7.9 million barrels
higher than China's. Under the importer rule the table follows China.

**Comtrade's copy of US exports differs from EIA's in four months.** January,
February, June, July, October to December agree to the thousand barrels; March, April,
May and September differ (for example March: Comtrade 8.17, EIA 5.87 million
barrels; over the four months the totals nearly match, 31.13 and 31.09 million). Comtrade's US months were
released in 2024 and not updated since, so EIA probably carries later Census revisions.
This does not affect the table (China's record wins) but matters for any link where
the US record is used.

**US weights are not comparable.** The US export records imply about 6.3 barrels per
tonne, heavier than any crude; China's records imply 7.37 to 7.44 for Russian crude
and 7.16 to 7.57 for US crude. Use the US records' barrels, not their tonnes. In 2024
no table value comes from a non-zero US record.

## Gaps and what could not be obtained

- **Russia's own trade statistics.** Russia filed no monthly data to Comtrade after
  December 2021 (getDA above). Every Russian row is therefore built from China's and
  the US's records (`mirror`). Russia's flows to other countries are not in this slice.
- **China's customs (GACC) directly.** The English monthly bulletin page
  (`http://english.customs.gov.cn/statics/report/monthly.html`) opens, but crude
  imports by country of origin are in the interactive query system
  (`stats.customs.gov.cn`), which refused automated access (HTTP 412); it was not
  used, and no attempt was made to get around it. China's monthly figures here are China's own submissions
  to Comtrade. For 2025 onward (the holdout window) Comtrade has no Chinese monthly
  data yet (latest period December 2024), so GACC tables will be needed then and may
  require the owner to download them by hand.
- **US Census international trade API.** `https://api.census.gov/data/timeseries/intltrade/imports/hs`
  now redirects every keyless request to `missing_key.html`, so it is **blocked
  pending a key**. Setup if wanted: request a free key at
  <https://api.census.gov/data/key_signup.html>, put `CENSUS_API_KEY=<key>` in the
  project's untracked `.env`, and never paste it into chat or commit it. No Census
  reader exists yet; it would add revised US figures (see the EIA comparison above).
  The US data used here are the Census figures as published through Comtrade.
- **Iranian crude relabeled as other origins** does not touch this slice but will
  matter when Iran is added (holdout plan, Section 1.7).
- **Value bases differ.** China's values are CIF, the US's exports FOB; they are not
  converted. Since November 3, 2026 the table also carries the month's Brent price
  from the saved Pink Sheet (`world_price_*` columns); sources and series choices in
  [`m5-world-prices-sources.md`](m5-world-prices-sources.md).

## Next steps

Extend the same pipeline to natural gas (HS 2711, with LNG and pipeline gas separate),
soybeans (1201) and wheat (1001), add Iran, extend the years back to 2010, and add a
GACC reader for 2025–2026.
