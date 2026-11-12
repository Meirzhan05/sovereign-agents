# Russia's and Iran's energy totals, January 2025 – August 2026: source record (B2)

**Date:** November 12, 2026. **Record version:** `b2-energy-totals-1`
(`tradeflows/energy_fill.py`, `RECORD_VERSION`). **For:** owner decision B2 of November
12, 2026 (`stage2-owner-decisions.md`), and the gap in
`m6-four-commodity-sources.md`, "Totals, January 2025 – August 2026".

## Summary

The four-commodity totals table has no value for 300 cells from January 2025:

- Russia's and Iran's crude oil, LNG and pipeline gas, exports and imports: 12 series ×
  20 months = 240 cells;
- China's exports of the same three: 3 × 20 = 60 cells.

The owner decided (B2): (a) world totals only, from unofficial sources, each page checked
first to show no figure by destination or origin, labeled `estimated`; (b) where a
series has no clean source, repeat its 2024 monthly pattern, labeled a stand-in.

Every one of the 300 cells now has a labeled value or a recorded reason:

| Result | Cells | Label in the world inputs | Series |
|---|---:|---|---|
| (a) estimate from a clean page | 36 | `estimated` | Russia's crude, LNG and pipeline-gas exports, January–December 2025 |
| (b) 2024 stand-in | 184 | `provisional` | Russia's three exports in January–August 2026; Russia's three imports; Iran's crude, LNG and pipeline-gas exports; Iran's LNG and pipeline-gas imports |
| no value, reason recorded | 20 | `provisional`, no value | Iran's crude imports: the table has no 2024 value to repeat |
| no value, reason recorded | 60 | `provisional`, no value | China's three exports: outside B2 |

Only three clean sources were found, all annual 2025 figures for Russia. No clean
monthly figure exists for any series. No clean figure of any period exists for Iran, for
any import series, or for any month of 2026.

The 264 provisional cells keep a holdout run from starting (owner, November 9, 2026: a
holdout run refuses to start while `provisional_count` is above zero).

## How the pages were checked (TM6)

The rule: never open or record a 2025–2026 trade figure by destination or origin; a page
that shows one is not used, and the page and the reason are recorded.

1. **Two search summaries reached the lead session before the check below was set up**
   (see "Exposure log"). After that, the lead session ran no more searches.
2. **A separate reader (a Claude subagent) did all other searching and reading.** It
   was told to report only world totals. For a page with any 2025–2026 figure or share
   by destination or origin, it reported only the page and the kind of figure, never
   the number. It read pages through a fetch step that answered "does the page show
   such a figure, yes or no, and of what kind" before any total was quoted. It did not
   open the full IEA Oil Market Report PDFs, which hold export tables by destination.
3. **The three used pages were saved** with the project's snapshot code
   (`tradeflows.snapshot`, sidecar with URL, retrieval time and sha256) on November 12,
   2026, to `~/sovereign-agents-data/raw/b2_energy_totals/2026-11-12/`. The same files
   are on Stetson at the same path; the sha256 values match.
4. **The saved copies were scanned again**, because a live page's side headlines can
   change after it was read. A script flagged any sentence with a partner name (China,
   India, Europe, Turkey, and others, in Russian and English), a digit and a volume or
   year word, and printed only the counts. One sentence was flagged, on the
   Ekonomichna Pravda page. A second separate reader classified it without quoting it:
   a headline about a company's share price after a leader's visit, with no trade
   figure. The other two pages had no flagged sentence.
5. **The quoted sentence was found in each saved copy** by a script.
6. **Wayback Machine copies.** The availability API (read only) lists a capture of the
   Alta-Soft page (2026-08-04) and of the Ekonomichna Pravda page (2026-08-21), and
   none of the Rossiyskaya Gazeta page. No new capture was requested. The saved copies
   in step 3 are the copies of record.

## Used

All accessed November 12, 2026. Each value covers calendar 2025 and is a world total.

| Series | Value | Source (publisher; who states it) | Published | URL | Saved copy, sha256 |
|---|---|---|---|---|---|
| Russia, crude oil exports | 238 Mt | Alta-Soft, relaying Interfax; Deputy Prime Minister A. Novak, 2025 results | 2026-02-27 | https://www.alta.ru/external_news/126026/ | `alta_126026_novak_crude_2025.html`, `3b0dae1d…ae923cc` |
| Russia, LNG exports | 30.3 Mt ("about 42 bcm") | Rossiyskaya Gazeta; the Ministry of Economic Development's forecast, base year 2025 | 2026-05-13 | https://rg.ru/2026/05/13/pogoda-v-bochke.html | `rg_2026-05-13_mer_lng_2025.html`, `f42ee5ac…525e9b4` |
| Russia, pipeline-gas exports | 103.5 bcm | Ekonomichna Pravda; an International Gas Union estimate | 2026-05-22 | https://epravda.com.ua/rus/svit/kto-eksportiruet-bolshe-vsego-gaza-po-truboprovodam-ne-rossiya-821939/ | `epravda_821939_igu_pipeline_2025.html`, `7a0fc549…f923979f` |

The quoted sentences, in the pages' Russian, with a translation:

- Crude: "Экспорт нефти из России по итогам 2025 года составил 238 млн тонн" ("Russia's
  oil exports for 2025 totaled 238 million tonnes"). The same page gives oil-product
  exports separately, so the 238 Mt is crude oil.
- LNG: "с 30,3 млн тонн (около 42 млрд кубометров) в 2025 году" ("from 30.3 million
  tonnes (about 42 billion cubic metres) in 2025").
- Pipeline gas: "российский экспорт составил лишь 103,5 млрд кубометров" ("Russian
  exports amounted to only 103.5 billion cubic metres").

**How they enter the table.** Each total is spread over January–December 2025 in
proportion to the series' own 2024 months. The table's 2024 months are equal monthly
volumes (an annual figure spread evenly), so each 2025 month gets one twelfth of the
volume. That is also why February's rate in kb/d is higher than other months': the
table's own 2024 rule spreads volumes, not daily rates.

| Series | Monthly value, 2025 | 2024 in the table (stand-in source) |
|---|---|---|
| Russia, crude exports | 19.83 Mt a month (4,683 kb/d in a 31-day month) | 226.2 Mt; OPEC bulletin, 4,524 kb/d |
| Russia, LNG exports | 3.483 bcm a month (30.3 Mt × 1,379.56 m³/t) | 43.07 bcm (31.2 Mt); partners' mirror |
| Russia, pipeline-gas exports | 8.625 bcm a month | 115.9 bcm; OPEC gas exports less LNG |

**Caveats on the used values** (each is on the cells' notes):

- **Crude: two clean figures disagree.** Novak's 238 Mt (February 27, 2026) is used. The
  Ministry of Economic Development's forecast base gives 230.8 Mt for 2025, 3% lower
  (finance.mail.ru, relaying TASS, May 12, 2026,
  https://finance.mail.ru/article/mer-ozhidaet-uvelicheniya-eksporta-nefti-iz-rossii-na-28-v-2026-godu-69208461/;
  clean). Novak's figure was chosen because it is a statement of the year's result and
  was published first. The owner may prefer the other.
- **Compiler breaks.** The table's 2024 values come from OPEC's bulletin (crude, pipeline
  gas) and partners' records (LNG). The 2025 values come from the Russian government
  (crude, LNG) and the International Gas Union (pipeline gas). So 2024 to 2025 is not
  like for like.
- **Pipeline gas.** The page does not state the gas's reference conditions, or whether
  exports to former Soviet states are included. It is an industry association's
  estimate reported by a Ukrainian news site, not a government or company statement.
- **Vintage.** Each is an annual figure published after the months it covers and spread
  evenly. ADR 0043 wants an estimate published before month `t` (Decision 4) and a
  seasonal profile (Decision 5). The world-inputs builder labels OPEC-bulletin spreads
  `provisional` for that reason. B2 labels these `estimated`, and the builder applies
  B2 as decided; the difference is listed under "For the owner".

## Rejected

### IEA Oil Market Report, public overview pages

URL pattern `https://www.iea.org/reports/oil-market-report-<month>-<year>`, February
2025 to September 2026 (each covers the month before). The full PDF reports were not
opened.

| Pages | Reason |
|---|---|
| February, March, April, May, July, August, September, October, November 2025; March, May, June, July, August, September 2026 | No Russian or Iranian export volume (production only, or text without figures) |
| December 2025 | Russia: "total oil exports" for November 2025, crude and products together, so not a crude total. Iran: "oil loadings" with no period or crude-only scope |
| January 2026 | Iran: "loadings" for November–December 2025, not stated as crude only. Russia: export revenue only (a value, not a volume) |
| June 2025 | Shows a by-destination figure (a share of Iran's crude to a named country) |
| February 2026 | Shows by-origin and by-destination figures (an import volume from a named supplier; a flow to a named importer) |
| April 2026 | Shows a flow on a route into a named importing country |

The two crude-and-products figures above are world totals but not crude totals:
Russia's total oil exports "fell by roughly 400 kb/d in November to 6.9 mb/d"
(December 2025 page).

### Russia, crude oil

| Page | Reason |
|---|---|
| https://tass.com/economy/2092935 | A related headline shows a trade value with a named partner |
| https://www.thestar.com.my/news/world/2026/02/28/russia039s-oil-exports-edge-down-1-pct-in-2025-deputy-pm | Shows an export volume to a named region |
| https://ru.themoscowtimes.com/2026/02/27/update-1-novak-rf-sokratila-eksport-nefti-na-08-v-2524gg-a188348 | Shows a volume to a named region and a share to named countries |
| https://attaqa.net/2026/02/27/ (the Novak article) | The same kinds of figure |
| https://www.erembusiness.com/energy/eezq1ur | Access refused (HTTP 403) |
| government.ru, minenergo.gov.ru | No page with the figure found |
| finance.mail.ru (Ministry of Economic Development, 230.8 Mt) | Clean; not used because it conflicts with Novak's figure (above) |

### Russia, LNG

| Page | Reason |
|---|---|
| https://tass.com/economy/2075489 (Novak, about 32 Mt) | Production, not exports; a related headline shows a trade value with a named partner |
| Search summary, "Russia LNG exports 2025 total million tonnes Novak" | Its total comes from LSEG ship-tracking data, not an eligible source |
| January–June 2026 totals | Only from LSEG ship-tracking data; Novak gave no total |
| Novatek, preliminary 2025 operating data, https://www.novatek.ru/en/press/releases/index.php?id_4=7511 (January 20, 2026) | Clean, but a company's sales (76.6 bcm of gas including LNG) and production, not Russia's exports; no separate LNG volume |

### Russia, pipeline gas

| Page | Reason |
|---|---|
| https://finance.mail.ru/article/ocenka-eksporta-rossijskogo-truboprovodnogo-gaza-na-2026-god-povyshena-do-1175-mlrd-kub-m-69229584/ | Clean, but a 2026 forecast (117.5 bcm), not an actual |
| Gazprom "far abroad" totals | Not a world total; "far abroad" is itself a destination group |
| Novak, Energy Ministry | No 2025 total found; one search result says Novak gave none in his review of 2025 |

### Iran

| Page | Reason |
|---|---|
| https://en.shana.ir/news/665417/Shana; https://www.tehrantimes.com/news/518851/ (October 8, 2025) | Clean; the oil minister claims "record" crude exports but gives no volume |
| https://en.shana.ir/news/1605363/Shana (February 11, 2026); https://en.shana.ir/news/2564536/Shana (August 17, 2026) | Clean; no gas export or import volume |
| Search summaries on Iran's crude exports | Officials and the National Iranian Oil Company publish no volumes; the figures quoted come from tanker trackers, which B2 does not list |
| Persian search, gas trade in Iranian year 1404 | No total; the summary showed a planned import from a named supplier (exposure log) |

### Not searched in depth

Russia's imports and Iran's imports: their likely sources are figures by supplier, so
no clean world total was expected. Iran's LNG exports: the table's 2024 value is
essentially zero (partners recorded 0.1 kt).

## Stand-ins (rule (b))

Each repeats the table's own row for the same calendar month of 2024, volumes only (no
dollar value), labeled `provisional`. The reason on each cell reads: no unofficial
world total for this series and month passed the check, so the series repeats its own
2024 volume.

| Series | Months | 2024 in the table |
|---|---|---|
| Russia, crude exports | 2026-01 – 2026-08 | 226.2 Mt (4,524 kb/d), OPEC bulletin, spread evenly |
| Russia, LNG exports | 2026-01 – 2026-08 | 31.2 Mt (43.07 bcm), partners' mirror |
| Russia, pipeline-gas exports | 2026-01 – 2026-08 | 115.9 bcm, OPEC gas exports less LNG |
| Russia, crude imports | all 20 | 0, OPEC bulletin |
| Russia, LNG imports | all 20 | 0, partners' mirror |
| Russia, pipeline-gas imports | all 20 | 11.0 bcm, OPEC bulletin less LNG |
| Iran, crude exports | all 20 | 78.3 Mt (1,566 kb/d), OPEC bulletin |
| Iran, LNG exports | all 20 | 0.1 kt in the year (essentially 0), partners' mirror |
| Iran, LNG imports | all 20 | 0, partners' mirror |
| Iran, pipeline-gas exports | all 20 | 8.97 bcm, OPEC gas exports less LNG |
| Iran, pipeline-gas imports | all 20 | 0, OPEC bulletin |

Known limits: Russia's 2025 pipeline-gas exports (103.5 bcm, above) were 11% below the
2024 value its 2026 stand-in repeats, so the 2026 stand-in is probably high.

## No value (reason recorded)

- **Iran, crude imports (20 cells).** The table's 2024 months are missing (no source),
  so there is no 2024 pattern to repeat. Iran's 2022 and 2023 annual filings had no
  crude-import record (zeros in the table).
- **China, crude, LNG and pipeline-gas exports (60 cells).** GACC's table (14) holds
  imports only, so the table has no source for China's exports from 2025. B2 covers
  Russia and Iran only. China exported little of these in 2024 (crude 0–0.54 Mt a
  month; LNG 0.01–0.29 Mt; pipeline gas 0.21–0.36 Mt).

## Exposure log (kinds only, no numbers)

Recorded under TM6. No figure below was used, and none is written here.

**Seen by the lead session** (search summaries, before the separate reader took over):

- Search "Novak Russia oil exports 2025 total million tonnes": a 2025 export volume to a
  named region (Europe), and a 2025 share going to two named countries together (China
  and India). RU→CN crude is a scored link; the share is for two countries together,
  not China alone.
- Search "IEA Oil Market Report 2025 Russian oil exports mb/d highlights": no
  by-destination figure.

**Seen only by the separate reader** (it reported the kinds, not the figures):

- IEA overview pages: June 2025 (a share of Iran's crude to a named country); February
  2026 (an import volume from a named supplier; a flow to a named importer); April 2026
  (a flow on a route into a named importer).
- Fetched pages: tass.com/economy/2092935 and /2075489 (related headlines with a trade
  value for a named partner); The Star, February 28, 2026 (an export volume to a named
  region); ru.themoscowtimes.com and attaqa.net, February 27, 2026 (a volume to a named
  region and a share to named countries).
- Search summaries: Novak's 2025 crude results (a share to named countries; a volume to
  a named region), in English and Russian; the Ministry of Economic Development's LNG
  forecast (a pipeline forecast to the "far abroad" group); Novak's 2025 pipeline gas
  (volumes to named countries and regions; a route volume to a named country), in three
  searches; Russia's LNG in the first half of 2026 (volumes and changes to named regions
  and countries; cargo volumes to a named country); Russia's crude in January–June 2026
  (a change in exports to a named country); Iran's gas in Iranian year 1404 (a planned
  import from a named supplier through a named transit country).

## For the owner

1. **Crude: Novak (238 Mt) or the Ministry of Economic Development (230.8 Mt)** for
   Russia's 2025 crude exports. Novak's is used.
2. **The label of a spread annual figure.** B2 says `estimated`; ADR 0043 Decisions 4
   and 5 would make an annual figure published after the month and spread evenly
   `provisional`, as the builder does for OPEC's bulletin. The builder follows B2.
3. **Iran's crude imports**: no 2024 value. A zero stand-in (Iran's 2022–2023 filings
   had none) would need the owner's word; it is not applied.
4. **China's energy exports from 2025** (60 cells): not covered by B2.
5. **Iran's crude exports.** No clean total was found, so the stand-in (2024's OPEC
   figure) is used. If a total is found later, note that most of Iran's crude goes to
   China, so a world total says much about IR→CN crude, a scored link.
6. **2026.** No clean source covers any month of 2026 for any series, so 2026 is all
   stand-ins. With the 2025 stand-ins and the cells with no value, 264 cells stay
   `provisional`, and a holdout run cannot start until each is resolved or the owner
   accepts it.
