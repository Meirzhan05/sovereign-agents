# OPEC Annual Statistical Bulletin vintages, editions 2019-2024 (rows Russia and IR Iran)

Researched November 15, 2026. No edition above 2025 was opened. The 2026 edition's press
release was seen only as a search-result title (launched 29 April 2026); it was not opened.

## 1. Publication (launch) dates

| Edition | Launch date | How established | PDF metadata (file in hand) |
|---|---|---|---|
| 2019 (54th) | 2019-06-03 | OPEC press release "OPEC launches 2019 Annual Statistical Bulletin", https://www.opec.org/pr-detail/331-03-jun-2019.html (date in the URL; body says "pleased to announce the release"); Rigzone article dated 04-jun-2019 reports its 2018 figures | created 2019-06-11. The downloaded file is a later re-export than the launch day (see caveat) |
| 2020 (55th) | 2020-07-13 | OPEC press release https://www.opec.org/pr-detail/302-13-jul-2020.html ("launched today"); S&P Global article 13 Jul 2020 | created 2020-07-13 |
| 2021 (56th) | 2021-09-30 | OPEC notice "OPEC to launch its Annual Statistical Bulletin 2021 on 30 September 2021" (reprinted at https://ca.marketscreener.com/news/latest/OPEC-to-launch-its-Annual-Statistical-Bulletin-2021-on-30-September-2021-36511310/ ; launch report https://www.euro-petrole.com/opec-launches-its-2021-annual-statistical-bulletin-n-i-22824). Postponed from an earlier announced 30 June 2021. Embargoed copies went to journalists 28 Sep 2021 | created 2021-09-21 |
| 2022 (57th) | 2022-06-28 | Launch report https://www.oilandgasonline.com/doc/opec-s-annual-statistical-bulletin-launched-in-vienna-0001 (June 28, 2022, OPEC text "launched its flagship publication today"); Reuters/The National 2022-06-28 | created 2022-06-23 |
| 2023 (58th) | 2023-07-11 | Report https://thedaily-ng.com/oil-market-opec-presents-annual-statistical-bulletin (launch Tuesday 11 July 2023, 14:00 CEST); The National 2023-07-11 https://thenationalnews.com/business/energy/2023/07/11/opecs-oil-export-revenue-surged-54-in-2022-amid-higher-prices . OPEC's own release not found | created 2023-07-07, modified 2023-07-11 |
| 2024 (59th) | 2024-07-02 | OPEC notice of launch "Tuesday, 2 July 2024, 14:00, OPEC Secretariat" (via https://daybreak.ng/the-organization-of-the-petroleum-exporting-countries-opec/); BNN Bloomberg article dated Jul 2, 2024 reporting the bulletin https://bnnbloomberg.ca/opec-s-oil-revenues-slumped-18-last-year-as-prices-eased-1.2092055 . OPEC's own release not found | created 2024-06-25 |
| 2025 (60th) | 2025-07-02 | OPEC press release https://www.opec.org/pr-detail/1484568-2-july-2025.html ("launched on 2 July 2025") | (not downloaded here; repo hash exists) |

Caveat: all launches fall mid-month, so under "latest edition published before the first day
of month t" each edition first applies from the following month (e.g. 2019 edition from
2019-07; 2021 edition from 2021-10).

## 2. Files (https://www.opec.org/assets/assetdb/asb-{edition}.pdf, downloaded 2026-11-15)

Saved in a local folder (not in the repository)

| Edition | sha256 |
|---|---|
| 2019 | 0c3688594d9676bad7711c2fcd72f165d314d430a8bc1cf86435c079d1127057 |
| 2020 | 5ebd30af487564d53a20468c62c1a55c81638a50b97d2a1d522e6ac7ecb11893 (matches OPEC_ASB_SHA256[2020] in the repo) |
| 2021 | b81ac27e9a6088d122726f8e3faa5a1a5aaba9fc0fe465798356e73c30e7f506 |
| 2022 | 328bba5b42d3af68c2eefb7ed21bc108e9e2771367e3888a9abd03b3b5731c9c |
| 2023 | 03c073721d57d6382ec29fe817a09544fefeba45820727755be9eddfccccfa64 |
| 2024 | 0bc89dde6dd87059750d9685c1d74d369238358ac1e199acd4b40a50fe9a9db8 |

Method: PyMuPDF word positions (each number's x position checked against the year header
column), plus a rendered image of the 2021 Table 9.4 page; every value was also checked
against the table's printed "% change" (or absolute "change" in 2024) column: all agree.
Page = the bulletin's printed page number (first text line on the page).

## 3. Transcription (values exactly as printed)

Units: crude 1,000 b/d; gas million standard cu m ("million s cu m").

### Edition 2019 (years 2018, 2017)
- Table 5.3 "World crude oil exports by country", p. 60: Russia 2017 5,061.5; 2018 5,069.1. IR Iran 2017 2,125.0; 2018 1,849.6.
- Table 5.7 "World imports of crude oil by country", p. 69: NO Russia row (inside "Eastern Europe and Eurasia / Others"); NO Iran row (inside "Middle East / Others").
- Table 9.4 "World natural gas exports by country", p. 117: Russia 2017 228,320; 2018 251,295. IR Iran 2017 12,927; 2018 12,327.
- Table 9.5 "World natural gas imports by country", p. 118: Russia 2017 18,150; 2018 19,203. IR Iran 2017 4,731; 2018 6,000.

### Edition 2020 (years 2019, 2018)
- Table 5.2 crude exports, p. 48: Russia 2018 5,206.8; 2019 5,253.0. IR Iran 2018 1,849.6; 2019 651.1.
- Table 5.6 crude imports, p. 54: NO Russia row; NO Iran row (same "Others" groupings as 2019).
- Table 9.4 gas exports, p. 80: Russia 2018 248,570; 2019 260,883. IR Iran 2018 12,327; 2019 8,800.
- Table 9.5 gas imports, p. 81: Russia 2018 15,100; 2019 14,659. IR Iran 2018 6,000; 2019 1,000.

### Edition 2021 (years 2020, 2019) - regional layout changed (OECD Americas etc.; Russia now its own region)
- Table 5.2 crude exports, p. 48: Russia 2019 5,253.0; 2020 4,653.5. IR Iran 2019 651.1; 2020 404.5.
- Table 5.6 crude imports, p. 54: Russia 2019 0.0; 2020 0.0. NO Iran row (Middle East "Others").
- Table 9.4 gas exports, p. 80: Russia 2019 262,400; 2020 199,928. IR Iran 2019 12,350; 2020 12,670.
- Table 9.5 gas imports, p. 81: Russia 2019 19,000; 2020 18,735. IR Iran 2019 1,270; 2020 1,270.

### Edition 2022 (years 2021, 2020) - values now printed as integers
- Table 5.2 crude exports, p. 48: Russia 2020 4,617; 2021 4,510. IR Iran 2020 404; 2021 763.
- Table 5.6 crude imports, p. 54: Russia 2020 0; 2021 0. NO Iran row.
- Table 9.4 gas exports, p. 80: Russia 2020 239,450; 2021 247,100. IR Iran 2020 11,520; 2021 18,425.
- Table 9.5 gas imports, p. 81: Russia 2020 8,590; 2021 9,100. IR Iran 2020 20; 2021 0.

### Edition 2023 (years 2022, 2021)
- Table 5.2 crude exports, p. 48: Russia 2021 4,510; 2022 4,780. IR Iran 2021 763; 2022 901.
- Table 5.6 crude imports, p. 54: Russia 2021 0; 2022 0. NO Iran row.
- Table 9.4 gas exports, p. 80: Russia 2021 242,810; 2022 184,400. IR Iran 2021 18,425; 2022 18,794.
- Table 9.5 gas imports, p. 81: Russia 2021 9,100; 2022 8,700. IR Iran 2021 0; 2022 0.

### Edition 2024 (years 2023, 2022) - gas tables renumbered 9.3 / 9.4
- Table 5.2 crude exports, p. 48: Russia 2022 4,780; 2023 4,586. IR Iran 2022 901; 2023 1,323.
- Table 5.6 crude imports, p. 54: Russia 2022 0; 2023 0. NO Iran row.
- Table 9.3 gas exports, p. 78: Russia 2022 169,940; 2023 175,745. IR Iran 2022 18,794; 2023 12,927.
- Table 9.4 gas imports, p. 79: Russia 2022 8,350; 2023 4,494. IR Iran 2022 0; 2023 0.

Notable revisions between vintages (all as printed): Russia gas exports 2023 = 175,745 in
ed. 2024 but 137,130 in ed. 2025 (repo); Russia gas exports 2022 = 184,400 (ed. 2023),
169,940 (ed. 2024), 168,660 (ed. 2025); Russia gas imports 2019 = 14,659 (ed. 2020) vs
19,000 (ed. 2021+); Iran gas exports 2019 = 8,800 (ed. 2020) vs 12,350 (ed. 2021+); Iran
crude exports 2024 in ed. 2025 = 1,566 vs 2023 = 1,323 (ed. 2024).

## 4. Python literals

```python
EDITION_PUBLISHED = {
    2019: "2019-06-03",
    2020: "2020-07-13",
    2021: "2021-09-30",
    2022: "2022-06-28",
    2023: "2023-07-11",
    2024: "2024-07-02",
    2025: "2025-07-02",
}

# (country, flow, product, edition, year, amount, table, printed page)
# Missing rows (country not listed; inside "Others") are omitted, see NO_ROW.
VINTAGE = [
    # Edition 2019
    ("RUS", "export", "crude_oil", 2019, 2017, 5_061.5, "5.3", 60),
    ("RUS", "export", "crude_oil", 2019, 2018, 5_069.1, "5.3", 60),
    ("IRN", "export", "crude_oil", 2019, 2017, 2_125.0, "5.3", 60),
    ("IRN", "export", "crude_oil", 2019, 2018, 1_849.6, "5.3", 60),
    ("RUS", "export", "natural_gas", 2019, 2017, 228_320, "9.4", 117),
    ("RUS", "export", "natural_gas", 2019, 2018, 251_295, "9.4", 117),
    ("IRN", "export", "natural_gas", 2019, 2017, 12_927, "9.4", 117),
    ("IRN", "export", "natural_gas", 2019, 2018, 12_327, "9.4", 117),
    ("RUS", "import", "natural_gas", 2019, 2017, 18_150, "9.5", 118),
    ("RUS", "import", "natural_gas", 2019, 2018, 19_203, "9.5", 118),
    ("IRN", "import", "natural_gas", 2019, 2017, 4_731, "9.5", 118),
    ("IRN", "import", "natural_gas", 2019, 2018, 6_000, "9.5", 118),
    # Edition 2020
    ("RUS", "export", "crude_oil", 2020, 2018, 5_206.8, "5.2", 48),
    ("RUS", "export", "crude_oil", 2020, 2019, 5_253.0, "5.2", 48),
    ("IRN", "export", "crude_oil", 2020, 2018, 1_849.6, "5.2", 48),
    ("IRN", "export", "crude_oil", 2020, 2019, 651.1, "5.2", 48),
    ("RUS", "export", "natural_gas", 2020, 2018, 248_570, "9.4", 80),
    ("RUS", "export", "natural_gas", 2020, 2019, 260_883, "9.4", 80),
    ("IRN", "export", "natural_gas", 2020, 2018, 12_327, "9.4", 80),
    ("IRN", "export", "natural_gas", 2020, 2019, 8_800, "9.4", 80),
    ("RUS", "import", "natural_gas", 2020, 2018, 15_100, "9.5", 81),
    ("RUS", "import", "natural_gas", 2020, 2019, 14_659, "9.5", 81),
    ("IRN", "import", "natural_gas", 2020, 2018, 6_000, "9.5", 81),
    ("IRN", "import", "natural_gas", 2020, 2019, 1_000, "9.5", 81),
    # Edition 2021
    ("RUS", "export", "crude_oil", 2021, 2019, 5_253.0, "5.2", 48),
    ("RUS", "export", "crude_oil", 2021, 2020, 4_653.5, "5.2", 48),
    ("IRN", "export", "crude_oil", 2021, 2019, 651.1, "5.2", 48),
    ("IRN", "export", "crude_oil", 2021, 2020, 404.5, "5.2", 48),
    ("RUS", "import", "crude_oil", 2021, 2019, 0.0, "5.6", 54),
    ("RUS", "import", "crude_oil", 2021, 2020, 0.0, "5.6", 54),
    ("RUS", "export", "natural_gas", 2021, 2019, 262_400, "9.4", 80),
    ("RUS", "export", "natural_gas", 2021, 2020, 199_928, "9.4", 80),
    ("IRN", "export", "natural_gas", 2021, 2019, 12_350, "9.4", 80),
    ("IRN", "export", "natural_gas", 2021, 2020, 12_670, "9.4", 80),
    ("RUS", "import", "natural_gas", 2021, 2019, 19_000, "9.5", 81),
    ("RUS", "import", "natural_gas", 2021, 2020, 18_735, "9.5", 81),
    ("IRN", "import", "natural_gas", 2021, 2019, 1_270, "9.5", 81),
    ("IRN", "import", "natural_gas", 2021, 2020, 1_270, "9.5", 81),
    # Edition 2022
    ("RUS", "export", "crude_oil", 2022, 2020, 4_617, "5.2", 48),
    ("RUS", "export", "crude_oil", 2022, 2021, 4_510, "5.2", 48),
    ("IRN", "export", "crude_oil", 2022, 2020, 404, "5.2", 48),
    ("IRN", "export", "crude_oil", 2022, 2021, 763, "5.2", 48),
    ("RUS", "import", "crude_oil", 2022, 2020, 0, "5.6", 54),
    ("RUS", "import", "crude_oil", 2022, 2021, 0, "5.6", 54),
    ("RUS", "export", "natural_gas", 2022, 2020, 239_450, "9.4", 80),
    ("RUS", "export", "natural_gas", 2022, 2021, 247_100, "9.4", 80),
    ("IRN", "export", "natural_gas", 2022, 2020, 11_520, "9.4", 80),
    ("IRN", "export", "natural_gas", 2022, 2021, 18_425, "9.4", 80),
    ("RUS", "import", "natural_gas", 2022, 2020, 8_590, "9.5", 81),
    ("RUS", "import", "natural_gas", 2022, 2021, 9_100, "9.5", 81),
    ("IRN", "import", "natural_gas", 2022, 2020, 20, "9.5", 81),
    ("IRN", "import", "natural_gas", 2022, 2021, 0, "9.5", 81),
    # Edition 2023
    ("RUS", "export", "crude_oil", 2023, 2021, 4_510, "5.2", 48),
    ("RUS", "export", "crude_oil", 2023, 2022, 4_780, "5.2", 48),
    ("IRN", "export", "crude_oil", 2023, 2021, 763, "5.2", 48),
    ("IRN", "export", "crude_oil", 2023, 2022, 901, "5.2", 48),
    ("RUS", "import", "crude_oil", 2023, 2021, 0, "5.6", 54),
    ("RUS", "import", "crude_oil", 2023, 2022, 0, "5.6", 54),
    ("RUS", "export", "natural_gas", 2023, 2021, 242_810, "9.4", 80),
    ("RUS", "export", "natural_gas", 2023, 2022, 184_400, "9.4", 80),
    ("IRN", "export", "natural_gas", 2023, 2021, 18_425, "9.4", 80),
    ("IRN", "export", "natural_gas", 2023, 2022, 18_794, "9.4", 80),
    ("RUS", "import", "natural_gas", 2023, 2021, 9_100, "9.5", 81),
    ("RUS", "import", "natural_gas", 2023, 2022, 8_700, "9.5", 81),
    ("IRN", "import", "natural_gas", 2023, 2021, 0, "9.5", 81),
    ("IRN", "import", "natural_gas", 2023, 2022, 0, "9.5", 81),
    # Edition 2024
    ("RUS", "export", "crude_oil", 2024, 2022, 4_780, "5.2", 48),
    ("RUS", "export", "crude_oil", 2024, 2023, 4_586, "5.2", 48),
    ("IRN", "export", "crude_oil", 2024, 2022, 901, "5.2", 48),
    ("IRN", "export", "crude_oil", 2024, 2023, 1_323, "5.2", 48),
    ("RUS", "import", "crude_oil", 2024, 2022, 0, "5.6", 54),
    ("RUS", "import", "crude_oil", 2024, 2023, 0, "5.6", 54),
    ("RUS", "export", "natural_gas", 2024, 2022, 169_940, "9.3", 78),
    ("RUS", "export", "natural_gas", 2024, 2023, 175_745, "9.3", 78),
    ("IRN", "export", "natural_gas", 2024, 2022, 18_794, "9.3", 78),
    ("IRN", "export", "natural_gas", 2024, 2023, 12_927, "9.3", 78),
    ("RUS", "import", "natural_gas", 2024, 2022, 8_350, "9.4", 79),
    ("RUS", "import", "natural_gas", 2024, 2023, 4_494, "9.4", 79),
    ("IRN", "import", "natural_gas", 2024, 2022, 0, "9.4", 79),
    ("IRN", "import", "natural_gas", 2024, 2023, 0, "9.4", 79),
]

# Tables with no row for the country (it sits inside an "Others" line)
NO_ROW = [
    ("RUS", "import", "crude_oil", 2019, "5.7", 69),  # inside Eastern Europe and Eurasia / Others
    ("IRN", "import", "crude_oil", 2019, "5.7", 69),  # inside Middle East / Others
    ("RUS", "import", "crude_oil", 2020, "5.6", 54),
    ("IRN", "import", "crude_oil", 2020, "5.6", 54),
    ("IRN", "import", "crude_oil", 2021, "5.6", 54),
    ("IRN", "import", "crude_oil", 2022, "5.6", 54),
    ("IRN", "import", "crude_oil", 2023, "5.6", 54),
    ("IRN", "import", "crude_oil", 2024, "5.6", 54),
]
```

## 5. EIA check

- Short-Term Energy Outlook: no. The January 2022 STEO
  (https://www.eia.gov/outlooks/steo/archives/jan22.pdf, read for this note) has
  international tables 3a (world liquids production, consumption, inventories by region),
  3b (non-OPEC production, Russia row), 3c (OPEC crude production, Iran row) and 3d (world
  consumption, Russia row). All trade tables (4a, 5a, 6) are U.S. only. The table set is
  the same across 2021-2022 editions. So STEO gives Russia/Iran production and
  consumption, never exports or imports.
- International Energy Statistics: the live database does carry country series for
  crude oil including lease condensate imports and exports, and dry natural gas imports
  and exports, but EIA publishes no dated archive of past vintages (it is one continuously
  revised database served through a JavaScript browser and the API). No vintage "as
  published before month t" can be pinned from EIA itself. Its values were not read here
  (the country page is script-rendered; the API needs a key). EIA Country Analysis Briefs
  (Russia, Iran) are dated documents with export figures in prose, a possible dated EIA
  alternative, not checked here.
