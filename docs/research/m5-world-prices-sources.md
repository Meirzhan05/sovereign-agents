# Milestone 5: monthly world prices from the World Bank Pink Sheet

Monthly world prices for crude oil, LNG, pipeline gas, soybeans and wheat, built by
`tradeflows/prices.py` (series, columns and rules in
[`tradeflows/README.md`](../../tradeflows/README.md#world-prices)). Milestone 6's
passive world market will trade at these prices (ADR 0031). Every number comes from
one saved file. No web page was opened and nothing was downloaded for this step.

## Source

| Field | Value |
|---|---|
| Publisher | World Bank, Commodity Markets ("Pink Sheet"), monthly historical data |
| Publisher page | <https://www.worldbank.org/en/research/commodity-markets> |
| File URL (as saved) | `https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx` |
| Saved copy | `~/sovereign-agents-data/raw/pinksheet/CMO-Historical-Data-Monthly-2026-11-01.xlsx` (586,099 bytes; the hand-written sidecar records no size, so `prices.py` names this sha256 as the one known exception) |
| Retrieved | 2026-11-01T19:49:06Z (sidecar) |
| sha256 | `ea1c350827878ea3bbe30e3cda16a13fd3bd5b409b8458940dc94a36b5a33154`; rechecked on November 3, 2026 and at every build |
| Edition | "Updated on October 02, 2026" (the October 2026 edition) |
| Coverage | January 1960 to September 2026, nominal US dollars, monthly averages |
| Access | Open file, no key |

The holdout plan (Section 1.7) lists the same edition and latest month, and gives
September 2026 Brent as $116.8/b. The saved file has the same value.

The workbook is read with the Python standard library (`zipfile`, `xml.etree`), so
no spreadsheet package was added. Sheets used: *Monthly Prices* for the numbers,
*Description* for each series' definition, and *Mismatch Details* for revisions
(below). The build checks the definitions against the text recorded in `prices.py`.

## Series and their definitions

The definitions are as the *Description* sheet states them, shortened here. The
exact text is in `SERIES` in `prices.py` and in each build's `manifest.json`.

| Series (column) | Unit | Definition | Used for |
|---|---|---|---|
| Crude oil, Brent (C) | $/bbl | UK Brent 38° API | **crude_oil, primary** |
| Crude oil, Dubai (D) | $/bbl | Dubai Fateh 32° API from 1985; Saudi Arabian Light 34° API before | crude_oil, alternative |
| Crude oil, WTI (E) | $/bbl | West Texas Intermediate 40° API | crude_oil, alternative |
| Crude oil, average (B) | $/bbl | Equally weighted average of Brent, Dubai and WTI spot | crude_oil, alternative |
| Liquefied natural gas, Japan (J) | $/mmbtu | Import price, CIF; "recent two months' averages are estimates" | **lng, primary** |
| Natural gas, US (H) | $/mmbtu | Henry Hub spot, Louisiana | lng, alternative (not an LNG price: blank `hs_codes`, explained in `note`) |
| Natural gas, Europe (I) | $/mmbtu | TTF from April 2015; April 2010 to March 2015, average import border price plus a spot component, including the UK; June 2000 to March 2010, excluding the UK | **pipeline_gas, primary (proxy)** |
| Soybeans (Y) | $/mt | From January 2025, US soybeans FOB US Gulf; January 2021 to December 2024, US Gulf Yellow #2 CIF Rotterdam; December 2007 to December 2020, "U.S. No. 2 yellow meal, CIF Rotterdam" (see below) | **soybeans, primary** |
| Wheat, US HRW (AL) | $/mt | No. 2 hard red winter, Gulf export price; June 2020 and earlier, no. 1 HRW ordinary protein, delivered US Gulf | **wheat, primary** |
| Wheat, US SRW (AK) | $/mt | No. 2 soft red winter, delivered US Gulf | wheat, alternative |

The reasons for each choice are in the README's series table. In short: the
holdout plan already fixes Pink Sheet Brent for crude. Japan LNG is the only LNG
price, and an Asian one. TTF stands in for pipeline gas, because no Asian or
Russia–China pipeline price is published. Soybeans have a single series. HRW is
the hard milling wheat closest to Russia's exports.

**A corrected definition.** For soybeans, December 2007 to December 2020, the
Description says "yellow meal". This is read as an apparent World Bank typo, and the
`basis` column says "U.S. No. 2 yellow soybeans, CIF Rotterdam". The segments before
and after are soybeans, and *Soybean meal* is a separate column with its own
definition (Brazilian pellets, 48% protein, for those years). The two series differ
in that month: December 2007 soybeans $504/t, soybean meal $433/t (column AA). The definition
check still compares against the World Bank's exact text, typo included.

Every other `basis` is the Description's own words for its months. The only other
gloss is "not stated in the Description" for European gas before June 2000, the
months the Description says nothing about. An earlier version added words such as
"spot" (Brent, Dubai, WTI) and "average import border price" (European gas before
April 2010) that the Description does not contain; they were removed.

The Description sheet's revision notes that touch these series:

- February 2026: LNG (Japan) corrected for 2024.
- March 2026: Wheat (US SRW) corrected for 2023 and 2024.
- September 2026: grain-price formatting fixed, with ".." for unavailable periods.

A later edition can revise earlier months, so each build records the edition and
hash it read.

## The Mismatch Details sheet

Every entry is checked, for any series, not only the chosen ones. Its commodity must
name exactly one *Monthly Prices* column (surrounding spaces ignored). Its month must
be in the sheet and its "Current Cell" in that column. No cell may be listed twice,
and "Current Display" must equal the file's value. All 152 pass.

The workbook's first sheet, *Mismatch Details*, is headed "Exact cell-by-cell
comparison; ..., …, and empty cells are treated as blanks". No other sheet mentions
it, and the publisher page was not opened for this step, so what it compares is
inferred, not stated. It lists 152 cells:

- 142 "Blank vs number": Barley and Sorghum, 2020-09 to 2026-07, blank in this file and
  numbers in the upload compared against;
- 10 "Value mismatch", all 2026-07, among them two chosen series.

| Series | Month | This file ("Current Display") | "Uploaded Display" |
|---|---|---|---|
| Soybeans | 2026-07 | 478 | 459 |
| Liquefied natural gas, Japan | 2026-07 | 13.85 | 11.8 |

Checked against the file: every "Current Display" value for a chosen series equals
the price this file holds, so the file holds the current values. The "Current Cell"
references are one row off this file's layout (2026M07 is row 805 here, and the
sheet says `Y806` and `J806`); the "Uploaded Cell" references (`Y805`, `J805`) match
it. The likely reading is that "Uploaded" is the previous edition, in which 2026-07
was the latest month and Japan LNG for it an estimate.

In the table both cells get `revised_in_edition` `yes`, the earlier value in
`previous_upload_price`, and a note. Japan LNG 2026-07 stays `reported`: in this
edition the estimated months are 2026-08 and 2026-09. The crude table carries the
same flag for Brent, which this edition does not list.

## Conversion factors

| From | To | Factor | Source |
|---|---|---|---|
| USD per barrel (crude) | USD per metric ton | × 7.32 bbl/t | UN Energy Statistics Yearbook 2023, Table II, conventional crude oil of average specific gravity (in the crude slice's snapshot; the crude table's factor) |
| USD per metric ton (soybeans, wheat) | USD per metric ton | 1 | The Pink Sheet's unit row, `($/mt)` |
| USD per mmbtu (LNG, gas) | USD per metric ton | none | No saved source has an mmbtu-per-ton factor for gas. Left blank, not estimated |

A converted price is labeled `estimated`. 7.32 is a world average, and China's own
2024 records imply 7.16 to 7.57 barrels per ton (crude slice note), so a price per
ton is approximate by that much.

**The bias for Brent runs one way.** Table II's row for conventional crude gives 1,164
litres per ton beside 7.32 barrels, about 0.86 t per cubic metre. Brent is lighter (38°
API, from the Description; a higher API gravity is a lower density), so a ton of Brent
is more than 7.32 barrels. Brent's price per ton in these tables is therefore low, by
about 2.8%. The figure comes from the API gravity convention, specific gravity =
141.5 / (API + 131.5), here 141.5 / 169.5 = 0.835, and the 42-US-gallon barrel of
158.987 litres. Together they give 1 / (0.835 × 0.158987) = 7.53 barrels per ton,
against 7.32 (7.32 / 7.53 = 0.972). Specific gravity is read as tons per cubic metre;
scaling by water's density at 60 °F (0.999) moves the result by 0.1%. The PR #50
review's first estimate of 3–4% was too high. The tables keep 7.32, the sourced
factor, and label the price `estimated`. For a comparison with Comtrade unit values of light crude, use the
price per barrel and the records' own barrels. Per ton, the unit values will look
higher than Brent by about this gap.

## What the table shows

- **Coverage.** From 2010-01 to 2026-09, every month of all ten series is published:
  2,010 rows, none `missing`. Months after September 2026 are not in this edition and
  would be `missing` if requested.
- **Estimates.** Japan LNG for 2026-08 ($15.27) and 2026-09 ($14.25) are labeled
  `estimated`, as the Description says. The label goes with the edition's last two
  months, not the last two published ones.
- **Revisions.** Soybeans and Japan LNG for 2026-07 are flagged `revised_in_edition`
  (above).
- **Brent against Dubai.** In 2024 the two were within $2.9/b of each other every
  month. In 2026 they part: March $103.7 vs $91.9, April $120.4 vs $92.7, September
  $116.8 vs $93.3. Which benchmark the world market uses matters in the holdout
  months; Dubai stays in the table for a sensitivity check.
- **Soybean break.** December 2024 is $409/t CIF Rotterdam, January 2025 $411/t FOB
  US Gulf. The two prices sit on different bases, so the break is labeled in `basis`.
- **Crude join, 2024.** Every month of the crude table has a Brent price. As a
  plausibility check only: China's CIF unit value for Russian crude (value ÷
  barrels) is below Brent in 11 of 12 months, $2.75/b below on average (range
  $5.50 below to $2.05 above). For US crude it is $3.73/b above on average. This is
  CIF against a spot benchmark, so it measures neither a discount nor freight
  exactly.

## Gaps

- **Gas in tonnes.** No mmbtu-per-ton factor has been saved. The gas slice should
  save one from an official source (for example a UN or IEA conversion table) along
  with its data.
- **No price for the actual flows.** The Pink Sheet has no Urals, ESPO, Iranian
  Light/Heavy, Russia–China pipeline gas or Black Sea wheat price. The chosen series
  are world benchmarks, not the prices these countries paid one another. The table's
  CIF and FOB unit values give the latter where customs data exist.
- **Edition lag.** The October 2 edition ends in September 2026. A newer edition
  needs `--download` after updating `PINKSHEET_URL`; the URL changes with each
  edition.
