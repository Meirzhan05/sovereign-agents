# Real-world trade tables (Milestone 5)

Monthly trade flows from official sources, used later to set the simulation's
starting state and needs. This folder holds code only. Raw snapshots and built tables
stay outside git, under `~/sovereign-agents-data/` (override with `SOVEREIGN_DATA_DIR`):

```
~/sovereign-agents-data/
  raw/tradeflows/hs2709_chn_rus_usa_2024/<snapshot date>/
    comtrade/  preview_hs2709_YYYYMM.json (12), availability_<ISO3>.json (3),
               partnerAreas.json, QuantityUnits.json
    eia/       MCREXCH1.html, MCRIM_NUS-NRS_1.html
    unsd/      energy_statistics_yearbook_2023_table_ii.pdf
    <every file>.source.json   source URL, publisher page, retrieval time, sha256, bytes
    manifest.json              written last: the snapshot is complete
  tradeflows/hs2709_chn_rus_usa_2024/<snapshot date>/
    crude_monthly.csv  eia_check.csv  summary.json  manifest.json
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

`download` makes about 20 requests, two seconds apart, into a snapshot folder named by
today's UTC date (`--snapshot` to choose); files already present are not fetched
again. No source needs a key. Both commands take `--year` (default 2024); the slice
folder is named after the year (`hs2709_chn_rus_usa_<year>`), and `build` refuses a
snapshot whose manifest records another year. `build` reads the complete snapshot with
the latest date name (other folder names need `--snapshot`), checks every listed file
against its recorded sha256, refuses unlisted files, and never touches the network.

Tests (fixtures only, no network):

```bash
uv run pytest tradeflows/tests -q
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
