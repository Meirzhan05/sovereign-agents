# tradeflows: the real-world data behind the simulation

The simulation plays China, the United States, Russia and Iran as they trade crude oil,
LNG, pipeline gas, soybeans and wheat. One round is one real month. A run covers July
2024 to August 2026: six warm-up months, then the test period (January 2025 to August
2026). This folder builds the real-world data that the simulation starts from and is
compared with. It downloads official trade and price data, converts the units, adds a
hand-written table of dated real events (tariffs, sanctions and similar), and writes one
JSON file that the simulation loads.

## Data sources

All downloads are free and need no key. Terms are those of each publisher.

| Source | What it provides | License or terms |
|---|---|---|
| [UN Comtrade](https://comtradeplus.un.org) | Monthly and yearly trade by country pair, 2010 to 2024 | UN Comtrade terms of use |
| [China customs (GACC)](http://english.customs.gov.cn/statics/report/monthly.html) | China's monthly total imports per commodity, 2025 onward | Public statistics; cite the source |
| [U.S. EIA](https://www.eia.gov) | US crude oil and natural gas trade (a cross-check and US gas volumes) | Public domain |
| [USDA PSD and WASDE](https://www.usda.gov/oce/commodity/wasde) | Soybean and wheat supply and trade by marketing year | Public domain |
| [OPEC Annual Statistical Bulletin](https://asb.opec.org/) (2015, 2020, 2025 editions) | Yearly Russian and Iranian crude oil and gas trade | OPEC terms; cite the source |
| [JODI-Oil](https://www.jodidata.org/oil/database/data-downloads.aspx) | Monthly crude oil totals, 2010 to 2015 | See the publisher's terms |
| [World Bank Pink Sheet](https://www.worldbank.org/en/research/commodity-markets) | Monthly world prices | CC BY 4.0 |
| [UN Energy Statistics Yearbook](https://unstats.un.org/unsd/energystats/pubs/yearbook/) and [Canada Energy Regulator conversion tables](https://apps.cer-rec.gc.ca/Conversion/conversion-tables.aspx) | Unit conversion factors | See the publishers' terms |
| News pages on Russian crude, LNG and pipeline gas exports | Rough 2025 totals where no official figure exists (see [Limits](#notes-and-limits)) | Cited in `energy_fill.py` |
| Official government pages (US, China, EU, UK, UN, OPEC and others) | The facts behind the event table and event texts | Cited per event in the JSON files |

## Where files go

Downloads and built tables stay outside git. They go under `~/sovereign-agents-data/`.
Set `SOVEREIGN_DATA_DIR` to use another folder.

```
~/sovereign-agents-data/
  raw/tradeflows/<dataset>/<snapshot date>/   downloaded files, each with a .source.json
                                              (URL, retrieval time, sha256); manifest.json last
  raw/pinksheet/                              saved World Bank Pink Sheet workbooks
  raw/world_inputs/legal/                     two legal texts used by the input file
  tradeflows/<dataset>/<snapshot date>/       built tables, summary.json, manifest.json
  world_inputs/world_inputs_<window>_<build date>.json   the simulation's input file
```

A snapshot is one dated folder. A build never uses the network. It checks every raw
file against its recorded sha256 and refuses unlisted files. A download skips files it
already has, so an interrupted download can simply be run again.

## How to build everything

Run the commands from the repository root, in this order. Every command has `--help`.

1. Download China's imports by origin for October 2017 to April 2022. The next build reads them.
   ```bash
   uv run python -m tradeflows.comparator download --snapshot 2026-11-05
   ```
2. Download the raw files for the five commodities (about 540 requests, two seconds apart, roughly 25 minutes).
   ```bash
   uv run python -m tradeflows.commodities.download
   ```
3. Build the trade tables from that download.
   ```bash
   uv run python -m tradeflows.commodities.build
   ```
4. Save the Pink Sheet and build the price table.
   ```bash
   uv run python -m tradeflows.prices --download
   uv run python -m tradeflows.prices
   ```
5. Download two small sets that the input file uses when present: Iran's seasonal pattern and the pipeline-gas shipping margin.
   ```bash
   uv run python -m tradeflows.seasonal --download
   uv run python -m tradeflows.pipeline_spread --download
   ```
6. Save the two legal texts, then build the simulation's input file for the test-period run.
   ```bash
   uv run python -m tradeflows.world_inputs --window holdout --download-legal
   uv run python -m tradeflows.world_inputs --window holdout
   ```

Two more commands check the hand-written files and need no download:

```bash
uv run python -m tradeflows.events
uv run python -m tradeflows.event_texts
```

An older, smaller crude-only table (China, Russia, US, 2024) comes from `tradeflows.download`
and `tradeflows.build`. The simulation does not need it.

`world_inputs` also has a `development` preset (warm-up July to December 2021, run
January to April 2022). Only the test-period preset may reach 2025. To use dates of
your own, give `--name`, `--warmup`, `--run` and `--base` as `YYYY-MM:YYYY-MM` ranges.
An existing file of the same name with different content is replaced only with `--force`.

## What each file does

| File | What it does |
|---|---|
| `download.py`, `build.py` | Crude-oil-only table (China, Russia, US, 2024) |
| `commodities/download.py` | Downloads the raw files for all five commodities |
| `commodities/sources.py` | Source URLs, file readers and the checks that block forbidden downloads |
| `commodities/resolve.py` | Combines the sources into one value per country pair, commodity and month |
| `commodities/build.py` | Writes the two trade tables and their manifest |
| `table.py` | The same combining rules for the crude-only table |
| `sources.py` | Source URLs and readers for the crude-only table |
| `prices.py` | Downloads and reads the Pink Sheet; writes the monthly price table |
| `units.py` | The one place that holds every unit conversion factor |
| `seasonal.py` | Spreads Iran's yearly totals over the months using partners' monthly records |
| `pipeline_spread.py` | Estimates the shipping margin (CIF over FOB) for pipeline gas |
| `wasde.py` | USDA forecast editions for Russian wheat and Chinese wheat and soybeans, typed in by hand |
| `energy_fill.py` | Fills Russia's and Iran's 2025 and 2026 energy totals (see Limits) |
| `events.py`, `holdout_events.json` | The table of real events, and its checker |
| `event_texts.py`, `holdout_event_texts.json`, `development_event_texts.json` | The short event texts that the countries read, and their checker |
| `comparator.py` | Chooses and checks the simple "no change" comparison forecast |
| `world_inputs.py` | Builds the simulation's input file |
| `snapshot.py`, `output.py` | Shared helpers: dated snapshots with hashes, and safe writing of tables |

### The trade tables

`commodities/build.py` writes two CSV files.

- `by_origin_monthly.csv` has one row per reporting country (China, US, Russia, Iran), partner, direction (import or export), commodity and month, from January 2010 to December 2024. The partners are the other three countries, `WLD` (the reporter's world total) and `ROW` (the rest of the world: the world total minus the three bilateral rows).
- `totals_monthly.csv` has each country's world total per direction, commodity and month, from January 2010 to August 2026. From 2025 it holds totals only.

Each row says where its number came from. The `status` column is `value`, `zero` or
`missing`. A label says whether the number is `reported` (the country's own record),
`mirror` (the partner's record) or `estimated` (converted, spread over months, or
otherwise derived). The `method` and `note` columns give the exact rule.

The main rules:

- The importer's record wins over the exporter's. The losing record stays in the `other_*` columns.
- A month that a country filed, with no record for the partner, is a zero. A month that nobody filed is `missing`. A missing value is never turned into 0.
- If only yearly totals exist (Iran, and some other cases), the yearly total is spread over the months and labeled `estimated`.
- Dollar values are never converted. Each keeps its basis (CIF or FOB).
- Each commodity uses the unit of the simulation: crude in barrels, gas in cubic metres, soybeans and wheat in tonnes.

### Unit conversions

`units.py` holds these factors. The trade tables, the price table and the input file all use them.

| Factor | Value | Source |
|---|---|---|
| Barrels per tonne of crude | 7.32 | UN Energy Statistics Yearbook, Table II |
| Cubic metres of gas per tonne (LNG and pipeline gas) | 1,379.56 | Canada Energy Regulator, LNG section |
| Cubic metres per cubic foot | 0.028317 | Canada Energy Regulator, volume section |
| Million mmbtu per billion cubic metres of gas | 37.912 | Energy Institute Statistical Review; Canada Energy Regulator |

The crude factor makes Brent's price per tonne about 2.8% too low, because Brent is a
light crude. Compare crude prices per barrel where you can.

### World prices

`prices.py` reads the monthly Pink Sheet and keeps one main price series per commodity.
It also keeps a few alternative series, such as Dubai crude, for comparison. The input
file uses only the main ones.

| Commodity | Main series |
|---|---|
| Crude oil | Brent |
| LNG | Japan LNG import price |
| Pipeline gas | Europe natural gas (a stand-in; no Asian pipeline price exists) |
| Soybeans | Soybeans (the basis changes in January 2025: Rotterdam CIF before, US Gulf FOB after) |
| Wheat | US hard red winter, Gulf export price |

A price the Pink Sheet leaves blank is `missing`, never 0 and never filled in. The
build refuses a Pink Sheet whose series definitions changed, until a person reads them.
The World Bank changes the file URL with each edition. Update `PINKSHEET_URL` in
`prices.py` before `--download`.

## The simulation's input file

`world_inputs.py` writes one JSON file for a window of months. For each round `t`, it
holds only data from month `t - 1` or earlier. It contains:

- Each country's need (imports) and sell amount (exports) per commodity: the totals of the previous month.
- The previous month's world price per commodity.
- Price bands, trade-size steps and shipping margins, from data before May 2022.
- Starting treasuries and storage capacity for each country.
- An access table: which country pairs may trade which commodity in which month. It follows physical links (pipelines), sanctions and tariffs from the event table.
- The unit factors used.

Every value is a cell with its `value`, `unit`, `label` and `source`. The label is
`reported`, `mirror`, `estimated` or `provisional`. A provisional cell has no sound source
yet and carries a `reason`. The file counts them (`provisional_count`) and lists each one.
A test-period run must refuse to start while any provisional cell remains. The file's `manifest` lists every
input file with its sha256, so the same inputs and code give the same hash.

## The events table and the event texts

`holdout_events.json` is a hand-written table of 38 real events in the test period, such
as tariffs, sanctions, price caps, OPEC+ decisions and disruptions in the Strait of
Hormuz. Each event has a short ID (for example `T1` or `H1`). The simulation turns
these events into rules, such as a blocked pair of countries or an added cost. Each row
records:

- the announcement date and the effective date, with a note where sources disagree;
- who acts and who is targeted (country codes `CHN`, `USA`, `RUS`, `IRN`, and codes for bodies such as `EU`, `UNSC` and `OPEC`);
- the measure type and the commodity codes (`2709` crude, `271111` LNG, `271121` pipeline gas, `1201` soybeans, `1001` wheat);
- the trade links the event is expected to change, with a direction (`+` or `-`) and a reason; eight events have no such link and carry a reason instead;
- source URLs and their publication dates;
- whether the event was anticipated before 2025, and whether the model may already know it from training documents.

An event has two key months. The countries read its text in its information month, the
earliest month in which a source about it was published. Its rule starts in its rule month,
the month of its first restriction. No text may reach the countries after its rule starts.
For most events the two months are the announcement month. The `description` field and
the notes are for researchers only. A model never sees them.

`events.py` checks the table and lists every problem it finds. Run it with
`--csv events.csv` to also write a flat copy. Blank fields stay blank and carry a reason
where the sources do not give the fact.

`holdout_event_texts.json` holds the short texts that the countries see. It has 37 texts for
36 events. Two events have no text because their source pages could not be dated. One event has two
versions: the first names only the war, the second adds the strait's closure. Each text states
only what its cited pages had published by then. A fixed template builds it, plus one quoted
sentence of at most 60 words. The file stores the template fields, the rendered `text` and
`one_line`, and excerpts with page hashes. `development_event_texts.json` does the same
for the development window.

A country sees the full text for two rounds from its month, then a one-line version for
six more rounds. `observation_events()` in `event_texts.py` returns what a round may show,
and `run_entry()` packages the texts for a run. `tradeflows.event_texts` also scans the texts for phrases
that could leak later facts. The phrase lists are in `data/event-phrases/phrases-v1.json` and
`phrases-v2.json`; see [`data/README.md`](../data/README.md). The list of events the model may know from
training is `data/known-events-2026-11-16.json`.

## The comparison forecast

The simulated trade is compared with a simple forecast: "no change", meaning each month
repeats the previous month's real flow. `comparator.py` tested this against a trend
forecast and a seasonal forecast on China's imports from October 2017 to April 2022. It
found that no change did best for all five commodities. The record is
`data/comparison-forecast.json`. To recompute it and check it against the record:

```bash
uv run python -m tradeflows.comparator choose
```

The forecast arithmetic itself is in `baseline_forecasts/`.

## Notes and limits

- **No test-period trade by partner.** The code downloads no trade split by partner for any month from January 2025. Blocking functions in `commodities/sources.py` refuse any such request, and the build checks again. From 2025 the tables hold only each country's world total. For wheat and soybeans, PSD is queried for total imports and exports only, never imports by origin.
- **China's 2025 and 2026 imports** come from the customs bulletin's table (14), one total per commodity. The download code fetches these pages from China customs' English site.
- **Russia's and Iran's 2025 and 2026 energy totals are estimates.** No official table is available. For Russia's 2025 crude, LNG and pipeline gas exports, `energy_fill.py` spreads a yearly total from a news page over the months, labeled `estimated`. For every other missing series it repeats the same month of 2024 as a stand-in, labeled `provisional`. Iran's crude imports and China's energy exports from 2025 have no value.
- **Iran files no monthly trade with Comtrade.** Its yearly totals come from Comtrade yearly records, partners' records or OPEC, and are spread over the months. Many Iranian values are therefore `estimated` or `mirror`.
- **OPEC's later bulletin is not used.** The 2026 edition reports 2025 crude exports by destination. The code refuses any edition after 2025.
- **US gas volumes** come from EIA, because Comtrade's US gas weights understate them. China's wheat total includes flour.
- **Pink Sheet limits.** The Pink Sheet marks Japan LNG for the latest two months of an edition as an estimate. The soybean price changes basis in January 2025, so values before and after are not like for like.
- **Some choices are marked provisional** in the input file, for example the price band, the shipping margin for pipeline gas, and gas storage days for Russia and Iran.
