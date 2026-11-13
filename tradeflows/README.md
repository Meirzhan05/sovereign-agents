# Real-world trade tables (Milestone 5)

Monthly trade flows from official sources, used later to set the simulation's
starting state and needs, monthly world prices from the World Bank Pink Sheet
([below](#world-prices)), and the table of holdout events
([below](#the-holdout-event-table)). This folder holds code and that hand-written
event table only. Raw snapshots and built trade tables stay outside git, under
`~/sovereign-agents-data/` (override with `SOVEREIGN_DATA_DIR`):

```
~/sovereign-agents-data/
  raw/tradeflows/hs2709_chn_rus_usa_2024/<snapshot date>/
    comtrade/  preview_hs2709_YYYYMM.json (12), availability_<ISO3>.json (3),
               partnerAreas.json, QuantityUnits.json
    eia/       MCREXCH1.html, MCRIM_NUS-NRS_1.html
    unsd/      energy_statistics_yearbook_2023_table_ii.pdf
    <every file>.source.json   source URL, publisher page, retrieval time, sha256, bytes
    manifest.json              written last: the snapshot is complete
  raw/pinksheet/
    CMO-Historical-Data-Monthly-<snapshot date>.xlsx   the World Bank Pink Sheet
    CMO-Historical-Data-Monthly-<snapshot date>.xlsx.source.json
  tradeflows/hs2709_chn_rus_usa_2024/<snapshot date>/
    crude_monthly.csv  eia_check.csv  summary.json  manifest.json
  tradeflows/world_prices/<Pink Sheet snapshot date>/
    world_prices_monthly.csv  manifest.json
  world_inputs/world_inputs_<window>_<build date>.json   (below, "World inputs")
```

First slice: crude oil (HS 2709) among China, Russia and the United States, January
to December 2024. Sources, coverage and gaps:
[`docs/research/m5-crude-slice-sources.md`](../docs/research/m5-crude-slice-sources.md).
The four-commodity tables (all five HS codes, Iran and the rest of the world,
monthly from 2010, totals only from 2025) are described
[below](#four-commodities); their files are under `four_commodities/`.

## Rerun

```bash
uv run python -m tradeflows.download
```

```bash
uv run python -m tradeflows.build
```

```bash
uv run python -m tradeflows.prices
```

`download` makes about 20 requests, two seconds apart, into a snapshot folder named by
today's UTC date (`--snapshot` to choose); files already present are not fetched
again. No source needs a key. Both commands take `--year` (default 2024); the slice
folder is named after the year (`hs2709_chn_rus_usa_<year>`), and `build` refuses a
snapshot whose manifest records another year. `build` reads the complete snapshot with
the latest date name (other folder names need `--snapshot`), checks every listed file
against its recorded sha256, refuses unlisted files, and never touches the network.
`build` also reads the latest saved Pink Sheet (`--pinksheet` to choose one), checks it
against its sidecar's sha256 and joins Brent to the crude table by month. `prices`
writes the full price table from the same file (`--start`, default `2010-01`; `--end`,
default the edition's latest month).

Tests (fixtures only, no network):

```bash
uv run pytest -q tradeflows/tests
```

## The table

`crude_monthly.csv` has one row per reporter, partner, flow (`import`, `export`) and
month: 3 countries × 2 partners × 2 flows × 12 months = 144 rows.

| Column | Meaning |
|---|---|
| `period` | `YYYY-MM` |
| `reporter`, `partner` | ISO 3166-1 alpha-3 (`CHN`, `RUS`, `USA`) |
| `flow` | `import` or `export`, from the reporter's side |
| `hs_code`, `commodity` | `2709`, `crude_oil` |
| `status` | `value`, `zero` or `missing` |
| `volume_t`, `volume_bbl`, `value_usd` | metric tons, barrels, US dollars |
| `*_label` | `reported`, `mirror` or `estimated`; blank when the number is blank |
| `value_basis` | the Comtrade field the value came from: `CIF` (`cifvalue`), `FOB` (`fobvalue`) or `primary` (`primaryValue`, basis not stated); importers' records normally give CIF and exporters' FOB |
| `record_of` | the country whose record supplied the numbers |
| `source`, `source_file` | the Comtrade record and the raw file it is in |
| `implied_bbl_per_t` | barrels ÷ tonnes when both were recorded (a quality check) |
| `other_record_of`, `other_status`, `other_volume_t`, `other_volume_bbl`, `other_value_usd` | the record that lost under the conflict rule, or `not_filed` |
| `note` | why a row is a zero, a mirror or missing; flags an importer's zero that overrides an exporter's recorded shipment |
| `world_price_series` | `Crude oil, Brent`, the Pink Sheet series joined on `period` ([World prices](#world-prices)) |
| `world_price_status` | `value`, or `missing` when the Pink Sheet has no price for the month (blank numbers) |
| `world_price_usd_per_bbl`, `world_price_usd_per_t` (+ `_label`) | Brent in US dollars per barrel as published (`reported`) and per metric ton at 7.32 barrels per ton (`estimated`, about 2.8% low for Brent; [World prices](#rules-1)) |
| `world_price_revised_in_edition`, `world_price_previous_upload` | `yes` and the earlier upload's USD per barrel where the Pink Sheet's *Mismatch Details* lists the month's Brent cell; otherwise blank |

The engine's country codes are the ISO 3166-1 alpha-2 forms (`CN`, `RU`, `US`).

## Rules

1. **The importer's record wins.** If the importer filed data for the month, its
   record is used; otherwise the exporter's. Both rows describing one shipment (A's
   exports to B, B's imports from A) carry the same numbers. A value is `reported`
   when it comes from the row's own reporter and `mirror` when it comes from the
   partner. The losing record stays in the `other_*` columns. Because the importer
   counts a cargo when it arrives, months follow the importer's calendar: a US cargo
   loaded in February can be China's March or April import.
2. **Zero versus missing.** Comtrade stores no zero-trade rows. A country that filed
   the month (per Comtrade's data-availability list) but has no record with the
   partner is a zero: `status` `zero`, numbers `0`. If neither country filed the
   month, the row is `missing`: numbers blank, labels blank. A returned record with no
   usable amount (Comtrade's 0 or blank in every field) is unavailable, not a zero:
   the other country's record is used, or the row is `missing` if that one is unusable
   too. A recorded amount is never replaced by 0. A record with an amount but no value
   leaves `value_usd` blank. When the importer filed no record but the exporter
   recorded a shipment, the importer's zero is kept, the row's `note` says so, and
   `summary.json` lists those months per link (none in 2024).
3. **Conversion.** Tonnes and barrels convert at **7.32 barrels per metric ton**, the
   UN Energy Statistics Yearbook factor for conventional crude oil of average specific
   gravity (Table II; source of record the 2021 edition, the snapshot saves the 2023
   edition, which states the same value). The factor is held in `tradeflows/units.py`
   ([Conversion factors](#conversion-factors-tm6-stage-2)). A converted volume is
   `estimated`, and so is any amount the reporter flagged as estimated. In 2024 every
   non-zero record carried both units, so no volume needed conversion. Dollar values
   are never converted or filled, and `summary.json` totals them per basis rather than
   adding CIF and FOB together.
4. **Codes.** Countries are ISO3; the build checks the M49-to-ISO3 mapping (156 CHN,
   643 RUS, 842 USA) and the quantity codes (8 kg, 19 barrels) against the
   snapshotted Comtrade reference files. Comtrade's 842 covers the United States,
   Puerto Rico and the US Virgin Islands. Only country totals are kept: customs
   procedure C00, all transport modes, no second partner; re-exports and re-imports
   are excluded.

## World prices

`world_prices_monthly.csv` has one row per month and price series, from the World
Bank's monthly Pink Sheet (`CMO-Historical-Data-Monthly.xlsx`, sheet *Monthly
Prices*). The saved copy is the November 1, 2026 snapshot in
`~/sovereign-agents-data/raw/pinksheet/`: the edition updated October 2, 2026, with
months from January 1960 to September 2026. Its sidecar records the URL, the
publisher page, the retrieval time and the sha256, which every build checks. This one
sidecar has no size field: it was written by hand, before `tradeflows/snapshot.py`
saved Pink Sheets. It is accepted only because `UNSIZED_SIDECARS` in `prices.py` names
its sha256 with that reason. Any other sidecar without a size is refused, and so is a
recorded size that does not match. 2010-01 to 2026-09 gives
2,010 rows (201 months × 10 series), none missing. Sources and series definitions:
[`docs/research/m5-world-prices-sources.md`](../docs/research/m5-world-prices-sources.md).

`--download` saves a new dated copy (`CMO-Historical-Data-Monthly-<UTC date>.xlsx`,
with a sidecar) only if that date has none. At download it checks only that the file
is a workbook with the *Monthly Prices* and *Description* sheets, so a bot-check page
is never saved but an edition that rewords a definition is. The build then refuses
that edition until someone reads the new definition and updates `SERIES`. A saved
`.xlsx` without a sidecar (an interrupted download) is skipped, with a warning, when
the latest file is picked. The World Bank's file URL changes with
each edition, so update `PINKSHEET_URL` in `tradeflows/prices.py` from the link on
<https://www.worldbank.org/en/research/commodity-markets> first; otherwise the old
edition is fetched again (the manifest's `edition` shows which one was read).

### The series

One primary series per commodity; the alternatives are kept in the table for
comparison and are not joined anywhere.

| Commodity (HS) | Primary series | Alternatives | Why |
|---|---|---|---|
| `crude_oil` (2709) | **Crude oil, Brent** (UK Brent 38° API) | Dubai, WTI, the three-way average | The holdout plan (Section 1.7) already fixes one Brent series from the Pink Sheet for every crude comparison, and closed-book question 11 scores monthly Brent against it. Brent is the benchmark most international crude is priced against. Dubai is kept because Gulf crude sold to Asia, Iran's included, is priced off Dubai/Oman, and the gap matters in 2026: Brent was $120.4 and Dubai $92.7 in April 2026 |
| `lng` (271111) | **Liquefied natural gas, Japan** (import price, CIF) | Natural gas, US (Henry Hub spot) | The Pink Sheet's only LNG price, and an Asian import price, the market China buys LNG in. Henry Hub is kept because US LNG export contracts are priced off it. It is not an LNG price, so its rows have a blank `hs_codes` and say so in `note` |
| `pipeline_gas` (271121) | **Natural gas, Europe** (TTF since April 2015) | — | A proxy. The Pink Sheet has no Asian pipeline-gas price, and the Russia–China contract price is not published. TTF is the Pink Sheet's only price for gas traded internationally by pipeline. Before April 2015 the series is an average import border price, not TTF |
| `soybeans` (1201) | **Soybeans** | — | The Pink Sheet's only soybean price. Its basis changes in January 2025, the first holdout month: US Gulf Yellow #2 CIF Rotterdam through December 2024, US soybeans FOB US Gulf from January 2025. The `basis` column says which applies; prices on the two sides of the break are not like for like. For December 2007 to December 2020 the Description says "U.S. No. 2 yellow meal, CIF Rotterdam". `basis` reads "yellow soybeans" instead, as a correction of an apparent World Bank typo: the segments before and after are soybeans, and soybean meal has its own column and definition (December 2007: soybeans $504/t, meal $433/t) |
| `wheat` (1001) | **Wheat, US HRW** (no. 2 hard red winter, Gulf export price) | Wheat, US SRW (soft red winter) | The flows this price serves are Russia's wheat exports to Iran and China. Russia exports mainly milling wheat, and HRW is the Pink Sheet's hard milling-wheat price; SRW is a soft wheat. The Pink Sheet has no Black Sea price. HRW's definition changed in July 2020 (no. 1 to no. 2) |

Each series' definition is copied from the Pink Sheet's *Description* sheet into
`SERIES` in `prices.py`, with the dates its definition changed (`segments`, shown per
row as `basis`). The build refuses a workbook whose Description no longer has that
exact text, so a redefined series needs a person to read it again.

`basis` uses the Description's own words for those months, spelling and typos
included ("prices excludes UK", "equally weighed"); its backtick degree mark is
written as °. A test checks that each `basis` appears in its definition. The
exceptions are the project's own glosses:

- **Natural gas, Europe, from 1960-01:** "not stated in the Description". The
  Description says nothing about the months before June 2000.
- **Soybeans, from 2007-12:** "U.S. No. 2 yellow soybeans, CIF Rotterdam". The
  Description says "yellow meal", read as an apparent World Bank typo (above).

### Columns

| Column | Meaning |
|---|---|
| `period` | `YYYY-MM` |
| `commodity`, `hs_codes` | as in the event table: `crude_oil` 2709, `lng` 271111, `pipeline_gas` 271121, `soybeans` 1201, `wheat` 1001. Henry Hub (`Natural gas, US`) is under `lng` with a blank `hs_codes`: it is a pipeline-hub price, kept for comparison |
| `series`, `role` | the Pink Sheet column header; `primary` or `alternative` |
| `status` | `value` or `missing` |
| `price`, `unit`, `price_label` | the number as published, in `USD/bbl`, `USD/mmbtu` or `USD/t` (metric ton) |
| `usd_per_t`, `usd_per_t_label` | US dollars per metric ton: crude converted, soybeans and wheat as published, gas blank |
| `usd_per_bbl`, `usd_per_bbl_label` | crude only, as published |
| `basis` | what the series measured that month, in the Description's words except the two glosses listed above; blank before the edition's first month |
| `revised_in_edition`, `previous_upload_price` | `yes` and the earlier value if the workbook's *Mismatch Details* sheet lists this cell ([below](#the-mismatch-details-sheet)); otherwise blank |
| `source`, `source_file` | sheet, column, edition date; the saved file's name |
| `note` | why a value is missing (unavailable, before the edition's first month, after its latest), estimated or revised; gas rows say no factor to tonnes; Henry Hub rows say it is not an LNG price |

### Rules

1. **Every number comes from the snapshot.** The Pink Sheet marks months without data
   with `…`, `...` or `..`; those, blank cells and months after the edition's latest
   month are `missing`: blank, never 0, never interpolated. So are months before its
   first month, with their own note. A published 0 stays 0. Any other text in a
   price cell, an error value such as `#N/A` included, stops the build.
2. **Labels.** A published price is `reported`. Japan LNG in the edition's last two
   months is `estimated` (2026-08 and 2026-09 in this edition), because the
   Description says "recent two months' averages are estimates". The rule follows
   the edition's months, not the last published ones: if the latest month were
   marked unavailable, it would be `missing` and only the month before it
   `estimated`. A converted price is `estimated`, as a converted volume is in the
   crude table.
3. **Conversion factors.**
   - USD/bbl to USD/t: × 7.32 barrels per metric ton (UN Energy Statistics Yearbook
     2021, Table II, conventional crude oil of average specific gravity; the crude
     snapshot saves the 2023 edition, same value). This is the crude table's factor,
     `tradeflows.units.BARRELS_PER_TONNE`.

     **This factor biases Brent's price per ton low.** The same row of Table II gives
     1,164 litres per ton, about 0.86 t per cubic metre. Brent is a light crude (38° API
     in the Pink Sheet's Description; a higher API gravity means a lower density), so
     a ton of Brent holds more than 7.32 barrels. `usd_per_t` for crude, and the crude
     table's `world_price_usd_per_t`, therefore run below Brent's true price per ton,
     by about 2.8%. The computation uses the API gravity convention, specific gravity
     = 141.5 / (API + 131.5) = 141.5 / 169.5 = 0.835 at 38° API, and the 42-US-gallon
     barrel of 158.987 litres. That gives 1 / (0.835 × 0.158987) = 7.53 barrels per
     ton, and 7.32 / 7.53 = 0.972. Specific gravity is taken as tons per cubic metre;
     scaling by water's density at 60 °F (0.999) changes the result by 0.1%. The
     factor itself stays 7.32, the crude table's sourced factor, and the price is
     labeled `estimated`, and the manifests carry the note
     (`conversions` here, `world_price_usd_per_t_note` in the crude build). Comtrade unit
     values per ton for light crude, such as US exports, will sit above this price by
     about that gap even where the price per barrel matches. Compare per barrel, using
     the records' own barrels, where they report them.
   - USD/t: the Pink Sheet's own unit, `($/mt)`, factor 1.
   - USD/mmbtu: not converted. No snapshot has a sourced factor for million British
     thermal units per ton of LNG or pipeline gas, so `usd_per_t` is blank. It will be
     added with the gas slice, from a source saved with that slice.
4. **Checks.** Before reading: the file's sha256 and size against its sidecar; the
   bytes that were checked are the bytes parsed. While reading: each series appears
   exactly once in the header with the expected unit, months run consecutively with
   no gaps, each definition matches `SERIES`, the edition date is present, and every
   *Mismatch Details* entry, for any series, matches the file. `--start` and
   `--end` must be real months (`YYYY-MM`, month 01 to 12), the first not after the
   last. Prices are in nominal US dollars, as the Pink Sheet publishes them.

### The Mismatch Details sheet

The workbook's first sheet, *Mismatch Details*, is not mentioned on any other sheet
of the workbook (the publisher page was not opened for this step). It says it is an "Exact cell-by-cell comparison"
and lists 152 cells as `Period`, `Commodity`, `Current Cell`, `Current Display`,
`Uploaded Cell`, `Uploaded Display` and `Difference Type`: 142 "Blank vs number"
(Barley and Sorghum, 2020-09 to 2026-07) and 10 "Value mismatch", all in 2026-07.

What was checked, not assumed, for every one of the 152 entries and for any series:
- the `Commodity` names exactly one *Monthly Prices* column (surrounding spaces are
  ignored);
- the `Period` is a month of the sheet;
- `Current Cell` is in that column;
- no cell is listed twice;
- `Current Display` is the value this file holds.

Any failure stops the build. The `Current Cell` references are one row below this
file's row for the month (2026M07 is row 805 here; the sheet says `Y806`), and
`Uploaded Cell` matches this file's rows. The reading used here, not stated by the
World Bank: the file holds the current values, and `Uploaded Display` is the value of
an earlier upload, most likely the previous edition.

Two listed cells are in chosen series:

| Series | Month | This file | Earlier upload |
|---|---|---|---|
| Soybeans | 2026-07 | 478 | 459 |
| Liquefied natural gas, Japan | 2026-07 | 13.85 | 11.8 |

Both rows get `revised_in_edition` `yes`, `previous_upload_price` and a note; the
manifest lists them under `mismatch_details`. Japan LNG 2026-07 is labelled
`reported`, because this edition's last two months are 2026-08 and 2026-09. It was
probably one of the previous edition's two estimated months, now revised, which is
what the flag shows. A later edition without the sheet flags nothing
(`sheet_present: false`); one whose entries disagree with its own prices stops the
build.

The crude build joins the primary crude series on `period`. A crude row whose month has
no price gets `world_price_status` `missing` and blank numbers. `join_prices` in
`prices.py` does the same for any table with a `period` column.

The crude table also carries `world_price_revised_in_edition` and
`world_price_previous_upload` (USD per barrel) from *Mismatch Details*. Its manifest
records the sheet's entry count and the Brent cells under
`world_price_mismatch_details`; the October 2 edition lists none for Brent.

By default the crude build joins the latest saved Pink Sheet. Its output folder is named
after the trade snapshot only, so the manifest records which file it holds: its
sha256, its edition and its path (`pinksheet_path`).

- **A different sha256 is refused.** The build will not overwrite a folder whose
  manifest records a different Pink Sheet sha256. This includes a byte-different
  re-upload of the same edition with the same prices, because the folder must name
  the exact file it was built from. The error names both files and editions. To
  rebuild the folder as it was, pass `--pinksheet` with the recorded path. To join the
  other file, move or remove the folder first.
- **Malformed manifests are refused.** A manifest that is not a JSON object, or that
  records the Pink Sheet without a sha256, is refused in the same way.
- **Some folders may be replaced.** That covers a folder from before the prices join
  (no `pinksheet` in its manifest) and a folder with no manifest. The manifest is
  removed before any output is replaced and written last, so a folder without one is
  an interrupted build.
- **Errors print without a traceback.** With no Pink Sheet saved, the build says to
  run `uv run python -m tradeflows.prices --download` or to pass `--pinksheet`. A
  corrupt or redefined Pink Sheet, or a bad trade snapshot, gets a one-line error.

## Four commodities

Milestone 6 needs real starting states, each country's monthly need (its total imports
of the previous month) and history for the baselines. `tradeflows/commodities/` extends
the crude slice to all four commodities and five HS codes: crude oil (2709), LNG
(271111), pipeline gas (271121), soybeans (1201) and wheat (1001), among China, the
US, Russia, Iran and the rest of the world, monthly from January 2010. Sources,
coverage and gaps:
[`docs/research/m6-four-commodity-sources.md`](../docs/research/m6-four-commodity-sources.md).

```bash
uv run python -m tradeflows.commodities.download
```

```bash
uv run python -m tradeflows.commodities.build
```

```
~/sovereign-agents-data/
  raw/tradeflows/four_commodities/<snapshot date>/
    comtrade/  monthly_YYYYMM.json (2010-01 to 2024-12), monthly_chn_exports_YYYYMM.json
               (2017-10 to 2022-04), annual_YYYY.json (2010 to 2024),
               totals_usa_YYYYMM.json (2025-01 to 2026-08, world totals only),
               mirror_RUS_YYYY.json (2013, 2014, 2019 to 2024), mirror_IRN_YYYY.json (2010 to 2024),
               flour_chn_YYYYMM.json, flour_chn_annual_YYYY.json (2010 to 2024: China's
               HS 1101 imports from the world, owner decision B1),
               availability_{M,A}_<ISO3>.json, partnerAreas.json, QuantityUnits.json
    gacc/      index_monthly_YYYY.html, table14_YYYYMM.html (2025-01 to 2026-08)
    jodi/      primary_YYYY.csv (2010 to 2015)
    eia/       n9133us2.html, n9132us2.html, n9103us2.html, n9102us2.html (US gas totals)
    psd/       availability_<commodity>.json, query_<commodity>.json (wheat, soybeans)
    opec/      asb-2015.pdf, asb-2020.pdf, asb-2025.pdf (Annual Statistical Bulletin)
    cer/       conversion-tables.html
    unsd/      energy_statistics_yearbook_2023_table_ii.pdf
  tradeflows/four_commodities/<snapshot date>/
    by_origin_monthly.csv  totals_monthly.csv  summary.json  manifest.json
```

The download makes about 540 requests, two seconds apart, and needs no key. A file
already saved is not fetched again. China's imports by origin for October 2017 to
April 2022 are **not** downloaded here: the build reads them from the comparator
snapshot (`raw/tradeflows/chn_imports_by_origin_201710_202204/2026-11-05/`, override
with `--comparator`), checks each file against its sidecar and that snapshot's
manifest, and records their hashes. The build reads the latest complete snapshot
(`--snapshot` to choose), refuses any file that does not match its hash or is not in
the manifest, and never touches the network.

### Blindness to 2025–2026 flows by origin

The holdout's scoring data are downloaded only after the runs (holdout plan TM6). So
**no trade value split by partner is downloaded for any month from January 2025**:

- Comtrade requests for 2025–2026 ask for the US's world total only
  (`partnerCode=0`); `sources.check_comtrade_blind` refuses any other request naming
  a 2025 or 2026 period, and `read_comtrade` refuses any 2025–2026 record whose
  partner is not the world, at download and again at build.
- China's 2025–2026 imports come from GACC's monthly bulletin **table (14) only**,
  "Major Import Commodities in Quantity and Value": one total per commodity. The
  index pages also list table (2), by country of origin, and table (16), by
  selected countries; only the table (14) row's links are followed.
- USDA PSD is queried for attributes 57 (Imports) and 88 (Exports) only.
  `check_psd_blind` refuses attribute 84, "TY Imp. from U.S.": each country's
  trade-year imports from the US, by origin. **USDA's bulk file
  `psd_grains_pulses_csv.zip` carries that attribute for every grain in it, wheat
  included, and as USDA's current release it very likely holds 2025/26: it must not be
  downloaded** (one copy was, before this code existed; sources document, "Blindness").
- JODI-Oil files are taken for 2010–2015 only, and hold country totals.
- **China's wheat flour** (HS 1101) is requested as China's imports from the world only,
  one period per request, 2010 to 2024 (`sources.comtrade_flour_url`); the request and
  every record are refused if they name another reporter, partner, code, flow or a
  period from 2025, at download and again at build.
- **Partner mirrors** (every reporter's records with Russia or Iran as the partner) are
  requested for 2010–2024 only; `comtrade_mirror_url` refuses a later year.
- **OPEC's Annual Statistical Bulletin** is taken in its 2015, 2020 and 2025 editions,
  which end in 2024. `check_opec_blind` refuses any later edition: the 2026 edition
  covers 2025, with OPEC members' crude exports by destination (its Table 5.1).
- The build checks the snapshot again: Comtrade URLs and records, PSD bodies, OPEC
  files (no edition after 2025, fetched from the bulletin URL) and GACC files (index
  pages and table (14) only; each table page must read as table (14)).
- A filed period counts as filed (a missing record read as a zero) only for the
  reporters whose records were downloaded: from 2025 only the US's. China's own 2025
  filings, once Comtrade lists them, cannot become zeros ahead of GACC.

### The by-origin table

`by_origin_monthly.csv`: one row per reporter (`CHN`, `USA`, `RUS`, `IRN`), partner
(the other three, `WLD` for the reporter's world total, `ROW` for the rest of the
world), flow, commodity and month, January 2010 to December 2024: 180 months × 5
commodities × 4 reporters × 5 partners × 2 flows = 36,000 rows.

| Column | Meaning |
|---|---|
| `period`, `reporter`, `partner`, `flow`, `commodity`, `hs_code` | as in the crude table; `commodity` is `crude_oil`, `lng`, `pipeline_gas`, `soybeans` or `wheat` |
| `status` | `value`, `zero` or `missing` |
| `method` | `monthly` (a Comtrade monthly record), `monthly_unit_value`, `eia`, `annual_spread`, `jodi`, `gacc`, `opec_asb`, `opec_asb_less_lng`, `partner_mirror`, `psd_spread` or `derived` (`ROW`); blank when missing |
| `volume_t` (+`_label`) | metric tons |
| `volume_bbl` (+`_label`) | barrels, crude only |
| `volume_m3` (+`_label`) | cubic metres of natural gas at 15 °C and 101.325 kPa, LNG and pipeline gas only |
| `value_usd` (+`_label`), `value_basis` | US dollars as recorded; `CIF`, `FOB` or `primary` (basis not stated) |
| `record_of`, `source`, `source_file` | whose record supplied the numbers, which record, and the raw file (`comparator:` for the comparator snapshot) |
| `other_record_of`, `other_status`, `other_volume_t`, `other_value_usd` | the record that lost the conflict rule (monthly rows) |
| `note` | why a row is a zero, a mirror, a spread or missing |

### The totals table

`totals_monthly.csv`: each country's world total per flow, commodity and month,
January 2010 to August 2026 (200 months × 5 × 4 × 2 = 8,000 rows). It is the `WLD`
rows of the by-origin table to December 2024 (the same cells, resolved once), then
totals only. Columns as above with `country` for `reporter` and no partner or
`other_*` columns. The engine's need for round `t` is the country's imports of
month `t − 1` (ADR 0031).

### Rules

1. **Monthly records, the importer's first**, as in the crude slice: a filed month
   without a record is a zero, a record without a usable amount is unavailable (never
   a zero), and a month neither country filed is missing, never 0. The losing record
   stays in `other_*`.
2. **US gas world totals** take EIA's monthly volume (million cubic feet, converted
   to cubic metres, `reported`; tons `estimated`) with Comtrade's dollar value (method
   `eia`): Comtrade's US gas weights understate the volume by half or more. Where
   Comtrade has no record for a month EIA has gas in, the value is blank, not $0.
   **Weights:** `netWgt`, else `qty` in kg, else `altQty` in kg (the crude slice's
   `sources.net_kg`, shared): China's December 2018 LNG imports and its pipeline-gas
   exports in 2022-11, 2024-03 and 2024-04 have their weight only in `altQty`.
   **Repeated amounts:** a Comtrade monthly record whose amount repeats in three or
   more months of the year (China's pipeline gas, 2018–2020) is labeled `estimated`.
   **Omitted products:** where a country's filing omits a product (`OMITTED` in
   `resolve.py`: Russia's pipeline gas, Iran's pipeline-gas exports and 2010 crude
   exports, China's pipeline gas in two months), a filed period without a record is not
   a zero; later steps may fill it, otherwise it is missing.
3. **A monthly record with a value but no quantity** (every US record for 2010–2015,
   and a few others) gets its tonnes or barrels from the same reporter's annual record
   for that year: the month's value times the annual quantity per dollar, labeled
   `estimated` (method `monthly_unit_value`). The value keeps its own label. Without
   such an annual record the volume stays blank.
4. **Fills, in this order, each labeled.** Where no monthly record answers:
   - **World totals:** China's GACC table (14) from 2025 (`reported`); for crude, the
     country's JODI-Oil total (`reported`, method `jodi`, no dollar value); the
     country's annual Comtrade record (to 2024); then, for Russia and Iran, the two
     fills below; for wheat and soybeans, USDA PSD's local marketing-year total.
   - **OPEC's Annual Statistical Bulletin** (Russia and Iran, crude oil and pipeline
     gas, 2010–2024): a year with no month resolved by the steps before, or whose
     months all hold a dollar value but no volume, gets the bulletin's annual figure
     spread evenly over its twelve months (`estimated`, method `opec_asb`; a kept value
     is named in the note). Crude: 1,000 b/d × 1,000 × the days of the year, in
     barrels. Gas: the bulletin's natural-gas exports or imports (million standard
     cubic metres, pipeline gas and LNG together) minus the year's LNG (method
     `opec_asb_less_lng`). For Russia the LNG is its own LNG world-total row of the
     same flow when that row has a volume in every month, otherwise the LNG its
     partners recorded; for Iran it is always the LNG its partners recorded, because
     Iran's own LNG export records (up to 25 Mt a year) are contradicted by its
     partners, who recorded at most 54 kt of LNG from Iran in a year (2019; under 1 kt
     in every other year) (`LNG_FROM_MIRROR`). A negative difference is 0, with a note.
     Where the LNG subtracted is the partners' record, a lower bound, the pipeline gas
     is noted as an upper bound (Russia 2022–2024, Iran every year). The figures are
     transcribed in `sources.OPEC_ASB` with table and page, and the build refuses a
     bulletin whose sha256 differs from the one transcribed.
   - **Owner decision B1 (November 12, 2026).** Where the bulletin or the partner mirror
     contradicts a country's own records, the own records are set aside in these years
     and the bulletin or mirror fills them (`PREFER_OPEC`, `PREFER_MIRROR` in
     `resolve.py`): Iran's LNG exports from the mirror (2010–2011, 2013–2023; the other
     years already were), Iran's pipeline-gas imports from the bulletin (2010–2011,
     2013–2023), Iran's 2018 pipeline-gas exports from the bulletin, and Russia's
     pipeline-gas exports and imports from the bulletin (2010–2011, 2013–2015). Each
     such row names the decision and the record it replaces; the by-origin table keeps
     that record in `other_*`. Russia's 2012 keeps its own dollar value, as before.
   - **Partner mirror** (Russia and Iran, LNG only, 2010–2024): a year still open gets
     the sum of every other reporter's annual records with that country, spread evenly
     (`estimated`, method `partner_mirror`). It is a lower bound: countries that filed
     nothing for the year are absent. Its value is the partners' own valuation, CIF
     for their imports, so Russia's LNG exports are FOB to 2021 and CIF 2022–2024 (a
     basis break, noted on each row). Group reporters (World, the EU) are refused, so
     no member is counted twice. It is not used for crude or pipeline gas, whose
     mirrors miss most of the trade (Turkey, Iraq and Belarus file no partner for gas;
     China records Iranian crude under other origins).
   - **Between two of the four:** the year's annual Comtrade record, the importer's
     first.
   - **Spreading.** An annual or marketing-year total minus the months already
     resolved in that year is spread evenly over the months left, never below zero,
     and labeled `estimated` (method `annual_spread` or `psd_spread`). A dollar value
     is spread only when the total has one and every resolved month's value has the
     same basis. Months of a marketing year that lie outside the table count as
     unresolved, so a partial year gets the full year's monthly share. An annual
     filing without a record for the partner is a zero. **A month to December 2024 in a
     marketing year that ends in 2025** (owner decision B1 (c)) takes the last complete
     marketing year's total (the one ending by December 2024) divided by 12, so no 2025
     trade enters a 2024 row; the 2025 months of that marketing year keep its own total
     divided by 12. This applies to 44 `WLD` rows (Russia's and Iran's wheat and
     soybeans, both flows, from July, September, October or April 2024).
   - **China's wheat imports include flour in both periods** (owner decision B1 (b)).
     From 2025 they are GACC's row "Wheat and wheat flour" (HS 1001 and 1101). To 2024
     the world total is HS 1001 plus China's HS 1101 imports from the world, resolved by
     the same rules (monthly record, annual unit value, annual spread in China's gap);
     each such row names the flour's amount and file. China's wheat imports by origin
     stay HS 1001, so its wheat `ROW` row includes flour from every origin (noted).
     China's wheat exports are HS 1001 only.
   - **Marketing years** come from PSD's own data-availability endpoint for each
     country and commodity, read from the snapshot: soybeans from October (China,
     Iran) or September (Russia, the US); wheat from July (China, Russia), April (Iran)
     or June (the US).
5. **The rest of the world** (`ROW`) is the reporter's `WLD` row minus its three
   bilateral rows, missing if any of them is. A negative difference becomes 0, labeled
   `estimated`, with the raw difference in the note. A value is derived only when all
   four values share one basis; otherwise it is blank. For China's crude this is the
   "W including Iran" link of ADR 0039 only if China's `IRN` row is added back.
6. **Labels**: `reported` (the row's own reporter, or its own JODI or GACC total),
   `mirror` (the partner's record), `estimated` (converted, spread, flagged estimated
   by the reporter, or clipped).
7. **Conversion factors** (holdout plan 1.0; accepted at TM6 stage 2 on November 10, 2026, see
   [Conversion factors](#conversion-factors-tm6-stage-2)). Each factor's source is
   saved in the snapshot and recorded in the build manifest.
   - Crude: **7.32 barrels per metric ton**, UN Energy Statistics Yearbook 2021,
     Table II (the crude slice's factor; the snapshot saves the 2023 edition, same
     value; biased low for light crudes, see [World prices](#rules-1)).
   - LNG and pipeline gas: **1 metric ton = 1,379.5 cubic metres of natural gas**,
     the inverse of the Canada Energy Regulator's "1.0 cubic metre of natural gas =
     7.2487 × 10⁻⁴ tonnes of LNG" (Energy conversion tables, LNG section; cubic metres
     at 101.325 kPa and 15 °C). The page calls its LNG values approximations that vary
     with feed gas composition. It is applied to pipeline gas too, which China and
     Comtrade record in tons. The build reads the number from the saved page and stops
     if the page no longer states it. Billion cubic metres (the plan's unit) are
     `volume_m3 / 1e9`.
   - Soybeans and wheat: tons, no conversion. GACC reports 10,000 tons and US$1,000;
     PSD 1,000 tons; JODI thousand tons and thousand barrels.
   - EIA's million cubic feet: × 10⁶ × **0.028317** cubic metres per cubic foot (Canada
     Energy Regulator, volume section: 14.73 psia and 60 °F to 101.325 kPa and 15 °C).
   - Dollars are never converted.

## Conversion factors (TM6 stage 2)

`tradeflows/units.py` is the one place that holds every unit conversion factor. The
crude and four-commodity tables, the world prices and the engine's real-unit version
(ADR 0041, not built) import from it, so reality and simulation use the same numbers
(holdout plan 1.0). The source record is
[`docs/research/conversion-factors-sources.md`](../docs/research/conversion-factors-sources.md):
the value, the page it comes from (published by December 2024, archived copy, sha256),
the alternatives and the owner's choices. **Status: accepted** by the owner on November
10, 2026, with every recommended choice (`units.STATUS`).

| Factor | Value | Source |
|---|---|---|
| Barrels per tonne of crude | 7.32 | UN Energy Statistics Yearbook 2021, Table II |
| Cubic metres of gas per tonne (LNG and pipeline gas) | 1 / 7.2487 × 10⁻⁴ = 1,379.56 | Canada Energy Regulator, LNG section (15 °C, 101.325 kPa) |
| Cubic metres per cubic foot | 0.028317 | Canada Energy Regulator, volume section |
| Million mmbtu per bcm (gross) | 40 MJ/m³ × 0.9478 mmbtu/GJ × 10³ = 37.912 | Energy Institute Statistical Review 2024 (GCV standard); CER energy terms |

`units` also has the conversions to the plan's units (kb/d with calendar days, bcm, kt)
and ADR 0041's payments in $ million. `tradeflows/tests/test_units.py` checks the
record's table against the module and fails if another module in `tradeflows` assigns a
factor itself. The archived source copies are saved under
`~/sovereign-agents-data/raw/conversion_factors/2026-11-09/` with sidecars and a
manifest.

## World inputs (Milestone 6, configuration version 11)

`world_inputs.py` turns the built tables into the one file the version-11 engine loads
for a window (ADRs 0041–0045 as accepted November 7, 2026, amended November 8). It
reads the four-commodity tables, the world prices, two saved legal texts and, for
holdout windows, the holdout event table; conversion factors and payments come from
`units.py` (section above). No network except `--download-legal`.

```bash
uv run python -m tradeflows.world_inputs --window development --download-legal
```

```bash
uv run python -m tradeflows.world_inputs --window development
```

A custom window: `--name <name> --kind development|holdout|comparison --warmup
YYYY-MM:YYYY-MM --run YYYY-MM:YYYY-MM --base YYYY-MM:YYYY-MM`. Presets: `development`
(warm-up July–December 2021, run January–April 2022, base July 2020 – June 2021; the
owner's November 9 choice for the Milestone 6 timed run) and `holdout` (warm-up July–
December 2024, test January 2025 – August 2026, base July 2023 – June 2024). Only a
holdout window may reach 2025; a development window stays inside January 2019 – April
2022 (TM1).

```
~/sovereign-agents-data/
  raw/world_inputs/legal/
    ecfr_31cfr560.201_<first warm-up month>-01.xml   31 CFR 560.201 as then in force
    fr_2022-05232_eo14066.txt                        Executive Order 14066 (87 FR 13625)
    <file>.source.json
  world_inputs/world_inputs_<window>_<build date>.json
```

**Cells.** Every value is `{value, unit, label, source}`, with a `reason` when the
label is `provisional`. Labels: `reported` (as the source reports it), `mirror`
(partners' records), `estimated` (converted, derived or set by an accepted rule),
`provisional` (no source yet, or one that does not meet the accepted rule).
`provisional_count` counts the provisional cells, `provisional_by_section` splits them,
and `provisional` lists each path and reason. A holdout run must refuse to start while
any remain (owner, November 9, 2026).

**What it holds.**

- `need` and `sell` per country, series and round month `t`: total imports and exports
  of month `t − 1` (ADR 0043 S2). Crude in kb/d for the month (ADR 0041 Decision 1), with
  `source_volume_kb`; gas in bcm; grains in kt. The table's `method`, status, volume
  label and note are kept on each cell. Labels: a partner mirror is `mirror`; a total
  spread from an annual or marketing-year figure (Comtrade annual records, OPEC's
  bulletin, USDA PSD) is `provisional` unless it is a zero from an annual filing, since
  ADR 0043 wants an estimate as published before month `t` (Decision 4) and a seasonal
  profile (Decision 5), and neither is downloaded or built; a missing total is
  `provisional` with no value.
- **Russia's and Iran's energy totals from 2025 (owner decision B2, November 12,
  2026).** The table has no source for Russia's and Iran's crude, LNG and pipeline-gas
  exports and imports from January 2025, nor for China's exports of the three (300
  cells). Before the month filter, `energy_fill.py` fills the missing ones: (a) a world
  total from an unofficial page checked to show no figure by destination or origin
  (`energy_fill.ESTIMATES`), spread over its months by the series' own 2024 months, is
  `estimated` (method `b2_estimate`); (b) otherwise the same calendar month of 2024 is
  repeated as a stand-in, `provisional` with its reason (method `b2_stand_in`; volumes
  only, no dollar value); (c) a series with no 2024 value to repeat (Iran's crude
  imports) and China's exports, which B2 does not cover, keep no value, with the reason
  (method `b2_no_value`). Only rows the table marks `missing` are filled, so a rebuilt
  table's own value wins. The manifest's `b2_energy_fill` counts the cells by method.
  Sources, used and rejected: `docs/research/b2-russia-iran-energy-totals-sources.md`.
- `world_price`: `W(t − 1)`, the Pink Sheet primary series of month `t − 1` (Brent,
  Japan LNG, Europe TTF as the pipeline-gas proxy, soybeans, US HRW wheat), with its
  basis. Soybeans carry the 2025-01 basis break (CIF Rotterdam to FOB US Gulf), used as
  published.
- `parameters`: the band (±30% in 15% steps, `provisional` until its pre-May-2022
  source is found); the size ladder (the largest monthly flow on an import row among
  the four in January 2019 – April 2022, to one significant figure, divided by 3, 9 and
  27); `transport_half_spread` (`τ_k`: half the median CIF/FOB ratio minus one over
  partner-years 2015–2021, from China's own CIF records and the partner's own export
  records summed by year; negative or absent values are `provisional`); `δ` for Russian
  crude (`provisional`, no source); `w = 0`; and, for holdout windows, `g_k`
  (`provisional`: the tables hold no Gulf-origin shares).
- `conversion_factors`: `units.py`'s mmbtu per bcm (37.912 million, gross), barrels per
  tonne and cubic metres per tonne, with the record's version; also mmbtu per million m³
  for the engine's gas unit. `provisional` while `units.STATUS` is `proposed`, `estimated`
  once the owner accepts the record (accepted November 10, 2026; files built before then
  still say `provisional`). Treasuries use the same factor for gas bills and
  carry the same label and reason.
- `treasury`: 2 × run length × the mean monthly import bill over the base months, in
  US$ million. Run length is the number of rounds the engine plays, warm-up included
  (10 for the development window). A month's bill is its imports times the same month's
  Pink Sheet price (the price the engine pairs with that need in the next round). Months
  without an import total are left out per series and the months used are recorded; a
  series with none in the base months uses the latest earlier months with one, labeled.
- `storage_capacity` per country and `crude_oil`, `gas` (LNG and pipeline gas
  together), `soybeans`, `wheat`: ADR 0045's days of use × the mean daily (need + sell)
  over the base months, in kb, bcm or kt. Days that await the second reader's recheck,
  the grain lower bounds from the October 2026 PSD download, and the two open gas cells
  (Russia, Iran; 90 days meanwhile) are `provisional`; the 90-day crude defaults are
  `estimated`.
- `access`: one row per directed pair, series and round month that is not plain open;
  anything unlisted is open. Grounds: physical connectivity (no pipeline on US↔CN, IR↔CN,
  US↔RU, US↔IR, RU↔IR; no LNG export from Iran), `provisional` until each cites a page;
  measures in force at the first warm-up month (31 CFR 560.201, Iranian goods into the
  US, `reported`; Iran's crude to W closed and China's tariffs on US goods entered as
  open, both `provisional`; for holdout windows Russia's crude netback discounted by
  `δ`); dated rows (Executive Order 14066 closes RU→US crude and LNG from 2022-03,
  `reported`; for holdout windows the engine-enforced events of ADR 0042 Decision 6
  from each `Event.rule_month`: H1, H2 and H4 close IR→CN crude, H1 and H4 limit W's
  crude and LNG to every buyer, H3 lifts H1 and H2, T1 and T3–T6 set China's tariffs on
  the listed US goods, rates `provisional` until the rule table exists). The most
  restrictive ground sets the state; each row lists its grounds.
- `manifest`: every file read with its sha256 and size (paths under the data root shown
  as `<data>/…`), the input builds' versions and commits, the event table's identity,
  the months read and the code commit. `content_sha256` is the sha256 of the canonical
  JSON of everything but itself and the build date, so a rebuild from the same inputs
  and code gives the same hash. An existing file of the same name and different content
  is replaced only with `--force`.

**Months read.** The base months, month `t − 1` for every round, and, only for a
treasury fallback, earlier months. A cell for round `t` never reads month `t` or later;
the totals reader refuses any other month. The ladder and `τ_k` read fixed pre-May-2022
spans of the by-origin table (ADRs 0041, 0042).

## The holdout event table

`holdout_events.json` has one row for each of the 38 holdout test events (T1–T9,
S1–S9, R1–R11, O1–O5, H1–H4). Milestone 6 will turn it into simulation rules:
sanctions as blocked pairs, tariffs as an added cost. It is written by hand, so it
lives in git beside the code. Every fact comes from four documents; the only web pages
opened were the cited sources, on November 3, 2026, to read their publication dates,
and three pages added on November 4 (below):

- `docs/research/holdout-plan.md`, Sections 2.1–2.8 and 3.4, as of commit `12a941f`
  on `milestone3-event-probes`. That branch adds S9 and revises T6 and T9; the plan on
  `master` still lists 37 events until the branch is merged.
- The three November 3, 2026 anticipation results on the same branch
  (`docs/research/probe-results/2026-11-03-anticipated-events.md` and the two
  `anticipation-sources` files).

```bash
uv run python -m tradeflows.events
```

```bash
uv run python -m tradeflows.events --csv events.csv
```

The first command validates the table and prints its counts; `--csv` also writes a
flat copy with every field, one row per event: lists joined with ` ; `, links as
`USA>CHN 2709 -` with any note in brackets, `blanks` as `field: reason`, and the
derived `rule_month` last. `load_events()` returns the
validated events and `table_identity()` the table version and sha256, which every
build or run that uses the table records.

| Column | Meaning |
|---|---|
| `id`, `section` | the plan's event ID and its Section 2 subsection |
| `announcement_date`, `effective_date` | `YYYY-MM-DD`, or `YYYY-MM` where the sources give only the month (H3) |
| `effective_basis` | `stated` (the plan gives a separate effective date) or `one_date` (it gives one date, which the plan's Section 2 reads as both) |
| `date_note` | the other side's dates, phases and end dates, and dates the sources disagree on |
| `event_month` | `t_e`, the announcement month (plan 1.0); checked against the announcement |
| `information_month` | the month the event's text may first reach the models (ADR 0036): the earliest month in `source_published`. Later than `t_e` for T6 and R9 (both still before their rules bind); blank for S4 and S5, whose pages could not be dated |
| `actor`, `target` | codes below; for an agreement both parties are actors and each is the other's target. `target` follows the plan's Countries column (rule below) |
| `countries_plan`, `commodities_plan`, `description` | the plan's Countries, Commodities and Event columns, as written. **`description` is researcher-only** and must never be shown to a model: it mixes in facts from pages later than `information_month` (H1's March to May shut-ins and April Brent prices, H4's September and October facts). No field of the table is model-visible text; Milestone 6 writes that text from the pages published by `information_month` (ADR 0036) |
| `measures` | one or more of `tariff`, `tariff_reduction`, `purchase_commitment`, `agreement`, `sanction`, `price_cap`, `import_ban`, `export_restriction`, `production_decision`, `membership_change`, `supply_disruption`, `blockade` |
| `products` | HS codes: `2709` crude oil, `271111` LNG, `271121` pipeline gas (natural gas in gaseous state), `1201` soybeans, `1001` wheat. The plan's "All four" is all five codes |
| `links` | the scored links of plan 2.7: `exporter`, `importer`, `product`, `direction` (`+` or `-`) and the plan's reason. Nodes are the four countries and `W`, the world market |
| `context` | for the 8 events with no scored link (T2, S4, S5, S6, R11, O3, O4, O5), the plan's reason |
| `compliance_date`, `compliance_note` | the 1.1(g) effective date of plan 2.7; blank where it gives none, and refused on an event that eases trade, has no restriction measure, or is context only |
| `rule_month_override`, `rule_month_note` | an owner decision that moves the month a rule binds, `YYYY-MM`, with its reason; set only for H1 (`2026-03`, owner decision of November 4, option (a) of ADR 0036), empty for every other event. `Event.rule_month` uses it before the 1.1(g) and effective dates |
| `sources` | the plan's source URLs, then any page added outside the plan (H1, H3, H4) |
| `source_published` | one publication date per source, from the URL, the page's own date line (Treasury, gov.uk and EIA pages, opened November 3, 2026; the three added White House and UN News pages, opened November 4), the date the plan gives for the page, the STEO edition in the file name, a Wayback snapshot of the publication month (R9's REPowerEU page), or a date stated on another dated page (R9's eur-lex source); blank where none is confirmed (a bot check, an empty page, a running or live page) |
| `information_note` | why `information_month` differs from `t_e`, why a source date is blank, how a date was found, and, for a source added outside the plan, its Wayback snapshot of the publication day and the exact sentences relied on |
| `anticipation`, `anticipation_partly` | `anticipated` or `surprise`. Owner decision, November 3: a partly anticipated event is reported as `anticipated`, with `anticipation_partly` true |
| `anticipation_signal`, `signal_dates`, `signal_urls` | the pre-cutoff signal, for anticipated events only; `signal_dates[i]` is the date of the page at `signal_urls[i]`, as the sources file dates it |
| `anticipation_note` | borderline labels, and for surprise events what was found and why it is not a signal |
| `known`, `known_source`, `excluded_from`, `excluded_to` | whether a training document describes the event as having happened (T1, T2, T4, T5, O1, O2, S1; plan 3.4), the evidence, and the months it excludes |
| `blanks` | each blank `actor`, `target`, `products` or `information_month`, with the reason |
| `note` | other facts from the plan, such as what was not verified |

Codes: `CHN`, `USA`, `RUS`, `IRN`, `GBR`, `ARE` are ISO 3166-1 alpha-3, as in the
crude table. Bodies have codes of their own: `EU`, `UNSC` (UN Security Council),
`OPEC`, `OPECPLUS` (the eight countries unwinding voluntary cuts, Russia among them).

Targets: every country the plan's Countries column lists other than the actors,
including those it names in parentheses as buyers, entities or terminals (T7 "CN (as
buyer)", R3, R5, R6 "CN (buyers)"). Countries the column marks as voting (S4),
participants (O1) or importers and rival suppliers (H1) are not targets, and Russia in
O2–O4 takes part in the actor OPEC+. "(EU measure)" and "(UK measure)" mark the actor.
A supply disruption (H1, H4) has neither actor nor target: the plan names no one who
acts, and its Countries column lists the affected parties (Iran's exports, China's
imports, the US and Russia as rival suppliers), not targets.

Dates follow the plan's order, announcement then effective date, with one exception:
O1's plan entry reads "2025-04 start; 2025-04-03", but the April 3 decision is the
announcement and the April start, scheduled on December 5, 2024, is the effective
part, so O1 stores 2025-04-03 then 2025-04.

Counts: 30 events with scored links (51 link entries) and 8 context only;
anticipated 8, partly anticipated 10 (reported as anticipated), surprise 20; 7 known.
Rules bind in the announcement month for 33 events; T6, R3, R8 and R9 bind in a later
month by their dates, and H1 in March by the owner's decision (below). Which date does what is
[ADR 0036](../docs/adr/0036-events-inform-at-announcement-and-bind-at-effective-date.md)
(accepted November 3, amended the same day): the models see an event's text in its
`information_month`, and its rules bind from `Event.rule_month`, the month of the 1.1(g)
compliance date (the first restriction of a scored link) or, where the plan gives none,
of the effective date. R9 applies from March 18 and binds in April; T4's rule binds on
China's April 12 date, which its scored links follow. No scored event's text may reach
the models after its rule binds.

**Pages added outside the plan** (November 4, 2026, after the PR #49 review). The
plan's pages for H1, H3 and H4 all date from after the month the rule binds, so the
engine would have closed or reopened the Hormuz links one or two rounds before any
country was told. One dated page from each event's own month was added after the
plan's sources, with the date line read on the page:

| Event | Page | Date line | What it states |
|---|---|---|---|
| H1 | White House video page, "President Donald J. Trump on the United States Military Major Combat Operations in Iran" | February 28, 2026 | only that US major combat operations in Iran began; nothing on the strait, shipping or oil |
| H3 | White House release, "President Trump's Iran Agreement Is America First in Action" | June 19, 2026 | the memorandum with Iran reopens the Strait of Hormuz to free navigation |
| H4 | UN News, "US-Iran war leaves shipping at near-standstill in Hormuz again" | 9 July 2026 | three merchant ships reportedly struck in the strait on July 7; shipping at a near-standstill |

H1's February page names the war, not the closure, which first appears on a dated page
in EIA's press release of March 10. UKMTO's advisory 003-26 and the JMIC and MARAD
notices of February 28, which do discuss the strait, answered an automated fetch with
HTTP 403 and were not read. The live pages have since gained links to later
stories, so each event's `information_note` cites the Wayback snapshot of the
publication day (`web.archive.org/web/20260228214030/…`, `…/20260619210513/…`,
`…/20260709160025/…`) and quotes the sentences relied on. The plan's next edit should
take these pages in. By the owner's decision of November 4 (ADR 0036, option (a)),
H1's rule waits until March, when the closure is on EIA's March 10 page, so H1's
February text states only that the war began and the closure enters with the rule.

**Validation** (`load_events` raises `EventTableError` listing every problem): an
unknown actor, target or link code; an unknown product, or a link product the event
does not list; a malformed date (other checks still run); an effective date before the
announcement, or a compliance date before the effective date; a `stated` event whose
two dates are equal, or a `one_date` event whose dates differ; an `event_month` that
is not the announcement month; an announcement outside January 2025 to September
2026; a signal dated after December 31, 2024, or signal dates and URLs of different
lengths; a missing or malformed source (the whole string must be a URL); a source
date missing, malformed or before the announcement, a blank one without an
`information_note`, or an `information_month` that is not the earliest source month;
a scored event with no confirmed `information_month`, or whose `information_month` is
after its `rule_month` (skipped when its dates are already out of order); a compliance
date on an event that eases trade, has no restriction measure or is context only; a
`rule_month_override` that is not a month, is before the effective month, is on a
context-only event or has no `rule_month_note`, or a note without an override;
an anticipated event without its signal, date or source, or a surprise with one; a
known event without its evidence and months, or whose window does not start in its
event month; a blank field without a reason; an event with both links and a context
reason, or neither; repeated IDs, links, sources, products or measures; unknown or
missing keys. Validation does not read `description` or the notes, which are
researcher-only. The tests pin every event's announcement and effective dates, Countries
and Commodities text, links, directions, 1.1(g) dates and sources to the plan's values
(`tradeflows/tests/holdout_plan.py`), the three added pages, their dates and snapshots,
and the table's sha256 (which only says the file changed; the content pins catch
drift).

**Left blank, because the sources do not fill them:**

- `actor` of H1 and H4: the plan does not say who began the military action or who
  resumed the strikes. `target` of H1 and H4 too: the plan names the strait and the
  shut-in producers, not a target.
- `target` of O1–O4: production decisions have none.
- `products` of T2 ("None directly"), S4 (nuclear, missile and arms measures) and S6
  (the page does not mention oil).
- `information_month` of S4 and S5: press.un.org answered with a bot check (not
  bypassed) and eur-lex with an empty page. The source dates of R8's UK FAQ entry,
  O1's EIA UAE analysis and H1's and H4's live EIA pages are blank
  too; `information_note` gives each reason.
- R7's 14th-package signal (2024-06-24): the sources file saw it only in search
  snippets, with no page opened, so it has no URL and is not a `signal_dates` entry.
- The day of H3 (EIA's July release says June 18; EIA's October article and the UN
  News story of July 9 say June 17; the plan gives both); it is stored as a month. H2
  was stored as May 2026 (the STEO month) until the owner's decision of November 8,
  2026; it now has CENTCOM's dates, April 12 and 13 (table `holdout-events-6`).
- R9's application date (2026-03-18) and phase-out dates on a dated page: the
  REPowerEU page as archived on February 3 gives adoption, publication and entry
  into force only, eur-lex was empty and the Council's January 26 release answered
  with HTTP 403. They come from the plan alone and cannot be in R9's February text.
- R3's EU-side effective date ($47.6 cap; plan Section 5); the effective date is
  the UK's, 2025-09-02.
- T8's effective date for ending the IEEPA tariffs: the plan's 2026-02-24 is the
  surcharge's start.
- O1's day for the April 2025 start of unwinding; stored as `2025-04`.
- Not in the plan, so not in the table: the end of T5's 90-day suspension and its
  August 2025 extension, the effective dates of China's T6 notices, General License
  126's wind-down date (R6), whether T1's tariffs still apply after November 2025,
  and tariff rates and cap levels as numbers (they are in the descriptions only).
  Milestone 6 needs the rates and end dates for its rule table.

## The event texts (stage 2, draft)

`holdout_event_texts.json` (`holdout-event-texts-4`) holds the fixed text per event that
the country models see (holdout plan 3.7; ADRs 0036 and 0044). It has 37 texts for the 36
events with a confirmed `information_month`. H1 has two versions: version 1 from February
2026, naming only the war, and version 2 from March 2026, adding the closure. S4 and S5
have no text.

- **Form (ADR 0044, accepted November 7, 2026).**
  - Each text is a fixed template, filled from its pages, plus one whole sentence quoted
    from a page, at most 60 words. The template is written once in `event_texts.py`:
    `render_part`, `render_text`, `render_one_line` and `MEASURES`.
  - The file stores the fields (`parts`, `quote`) and the rendered `text` and
    `one_line`. Validation fails if they differ.
  - Six texts have no quote pending an owner decision (`deviations_pending`). T1 and T3
    have none because their pages are Chinese only.
- **Content.** Each text states only what its cited pages published by its month said.
  It records those pages (the publication-month Wayback snapshot where one exists), the
  sha256 of the bytes read, and verbatim excerpts.
- **What reaches a model.** Only `text` and `one_line`, through
  `observation_events(payload, month)`. It returns the full text in its version's month
  and the next, then the one-line entry for six more rounds, then nothing (ADR 0044,
  Decision 2). It accepts only an exact `YYYY-MM` month, and refuses a file that is not
  `frozen` unless `require_frozen=False` is passed. That is for
  tests and test-world development only, never a holdout run.
- **Status.** The file is a draft, waiting for the owner's freeze. No second reader
  checks it (owner, November 12, 2026, stage-2 decision A6).

```bash
uv run python -m tradeflows.event_texts
```

The command validates the file and runs plan 3.5's phrase scan on `text` and `one_line`.
The scan matches phrases in order, allowing small gaps, after punctuation and case are
normalized. A phrase may not appear in a text shown before the month it first became
public. The command then prints the file's sha256, for recording in runs. Two options
extend it:

- `--pages DIR` also checks every excerpt against page texts saved as `DIR/<key>.txt`.
- `--scan PATH ...` runs TM1's scan of other 2026 text: `.py`, `.md`, `.json`, `.yaml`,
  `.txt` and similar files, for holdout phrases and years 2025–2030.
- `--window` validates the development window's file instead (below).

### The development window's texts

`development_event_texts.json` (`development-event-texts-1`, a draft) holds the texts for
the development window's dated access rows (ADR 0043 and ADR 0044, Decision 6). It lists
its own events, because the holdout event table covers 2025–2026 only. It has one text:

- **D1:** Executive Order 14066 as printed in the Federal Register of March 10, 2022,
  which bans US imports of Russian crude oil, LNG and coal. It is shown from 2022-03,
  the month its access row closes Russia's crude and LNG to the United States. The world
  inputs builder labels that row with `events: ["D1"]`.

The same template and checks apply, plus two: every month is before 2025, and no text
names a year from 2025 on. D1 has no quote: the order's only provision that states the
measure is a list item inside a sentence too long for the 60-word limit. That is an owner
decision, listed in `deviations_pending`. D1 is not frozen yet; as for the holdout file, the
owner freezes it and no second reader checks it (decision A6).

### The run entry

`run_entry(path, window=...)` validates a file and returns what a version 11
configuration carries as `event_texts`: the file's version and sha256 (read from the same
bytes), whether the owner froze it, and only the model-visible fields
of each text (`event_id`, `version`, `shown_from`, `text`, `one_line`). The engine
(`sovereign_agents/event_notices.py`) applies ADR 0044's timing to it and refuses an
entry that is not frozen for any run month from 2025 on.

## The primary comparator (stage 1)

`tradeflows/comparator.py` chooses and freezes the baseline that C1 compares the
country adapters with (holdout plan 7.3 BA1 and BA2; ADR 0038 item 3). Its docstring
states the rules. The baseline arithmetic lives in `baseline_forecasts/`, which the
holdout scorer imports too; it is frozen with the record, and its tests pin exact
outputs of the stage-1 code, so a change to a formula fails them even without the
snapshot. The result is no change for all five of China's series
([record](../docs/research/probe-results/2026-11-05-primary-comparator.md)).

```bash
uv run python -m tradeflows.comparator download --snapshot 2026-11-05
```

```bash
uv run python -m tradeflows.comparator download-crude-sensitivity --snapshot 2026-11-05
```

```bash
uv run python -m tradeflows.comparator choose
```

`download` makes 56 keyless Comtrade requests, two seconds apart, into
`<data root>/raw/tradeflows/chn_imports_by_origin_201710_202204/<snapshot>/comtrade/`,
with sidecars and a manifest written last. It never requests a month after April
2022 (TM6). `download-crude-sensitivity` saves China's 2018-03, 04, 05 and 12 crude
imports from every partner the same way, under
`chn_crude_all_partners_2018_sensitivity/<snapshot>/`. `choose` uses the snapshots
named in the results file, verifies every file and manifest against its sha256,
recomputes the choice and both sensitivities, and fails if the choice differs from
`FROZEN_COMPARATOR` or any recorded number differs. `--write` rewrites the results
file only after those checks pass and only from the recorded snapshots; it is for
the stage-1 record only.
