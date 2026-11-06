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
```

First slice: crude oil (HS 2709) among China, Russia and the United States, January
to December 2024. Sources, coverage and gaps:
[`docs/research/m5-crude-slice-sources.md`](../docs/research/m5-crude-slice-sources.md).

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
   UN Energy Statistics Yearbook 2023 factor for conventional crude oil of average
   specific gravity (Table II, snapshotted with the data). A converted volume is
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
     2023, Table II, conventional crude oil of average specific gravity). This is the crude table's
     factor, from the PDF in the crude snapshot.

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
| `announcement_date`, `effective_date` | `YYYY-MM-DD`, or `YYYY-MM` where the sources give only the month (H2, H3) |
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
- The day of H2 (EIA's May 2026 STEO gives none) and of H3 (EIA's July release says
  June 18; EIA's October article and the UN News story of July 9 say June 17; the
  plan gives both); both are stored as months.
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
