<!-- Committed November 8, 2026 from the shared session notes (PR #62 review, finding 15). Written November 5, 2026 by a delegated source search for ADR 0045; figures are as that search read them and must be rechecked on their pages by a second reader before the capacity table is frozen. -->

# M6 storage capacity: sources by country and commodity (researched 2026-11-05)

"Confirmed" means I opened the page and the figure is on it. "Snippet" means I saw the figure only in a search result. PSD is the USDA FAS PSD CSV download (apps.fas.usda.gov/psdonline/downloads/psd_grains_pulses_csv.zip and psd_oilseeds_csv.zip). The file is dated Oct 9, 2026, so it is a **post-2024 vintage** of the 2023/24 values. I read only marketing years 2022/23 and 2023/24.

| Country | Commodity | Figure | Unit | Measures | Source URL | Page date | Post-2024 | Confidence |
|---|---|---|---|---|---|---|---|---|
| US | Crude | 714; also 135.1 + 548.6 = 683.7 | million bbl | SPR authorized capacity (strategic); commercial working capacity, refinery plus tank/underground, as of Mar 31 2024 | energy.gov/ceser/strategic-petroleum-reserve ; eia.gov/petroleum/storagecapacity/crudeoilstorage.xlsx | SPR page undated (seen 2026); EIA released May 31, 2024 | SPR page yes (long-standing figure) | Confirmed |
| US | Gas | 4,666 design; 4,203 demonstrated peak | Bcf | Working-gas design capacity and demonstrated peak, Lower 48, Nov 2023 | eia.gov/naturalgas/storagecapacity/archive/2024/index.php | Apr 30, 2024 | No | Confirmed |
| US | Soybeans | 9.319 (ending stocks 2023/24) | Mt | Ending stocks. No soybean-only capacity exists; shared grain capacity is 13,592 M bu on-farm + 11,875.9 M bu off-farm (Dec 1 2023) | PSD ; esmis.nal.usda.gov/.../grst0124.txt | PSD Oct 2026; NASS Jan 12, 2024 | PSD yes | Confirmed |
| US | Wheat | 18.954 (ending stocks 2023/24) | Mt | Ending stocks; same shared grain capacity as soybeans | PSD ; grst0124.txt | as above | PSD yes | Confirmed |
| China | Crude | 37.73 (reserves at end-Jun 2017, 9 bases); phase-one capacity 16.4 | Mt; million m³ | Strategic inventory (NBS); phase-one design capacity of 4 bases (2014) | marketscreener.com/.../...-25742078 (relays english.gov.cn, Jan 3 2018; original failed TLS) ; chinaenergyportal.org/eight-additional-oil-stockpile-bases-built/ | Jan 2, 2018; Nov 20, 2014 | No | Confirmed (secondary relay for 2017) |
| China | Gas | >30 design working gas; 23 peak-shaving | bcm | UGS only (33 facilities, end-2023); LNG tanks excluded | paper.people.com.cn/zgnyb/html/2024-06/17/content_26065080.htm | Jun 17, 2024 | No | Confirmed (China Energy News, not NEA) |
| China | Soybeans | 43.311 (ending stocks 2023/24) | Mt | Ending stocks; national capacity is not public | PSD | Oct 2026 | Yes | Confirmed |
| China | Wheat | 134.523 (ending stocks 2023/24); all-grain capacity >700 | Mt | Ending stocks; capacity (snippet only) is all-grain, end-2023, from NFSRA via Xinhua | PSD ; world-grain.com/articles/20066 (HTTP 403) | Oct 2026; capacity n/a | PSD yes | Stocks confirmed; capacity not confirmed |
| Russia | Crude | none | — | Transneft tank capacity ">24 million m³" seen only in a third-party profile snippet | en.transneft.ru/about/ failed (certificate error) | — | — | Not confirmed |
| Russia | Gas | 72.662 (2022/23 season); 72.842 (2023/24, snippet) | bcm | Working-gas inventory at the start of withdrawal (Gazprom record), used as a capacity proxy | interfax.com/newsroom/top-stories/84386/ ; gazprom.com refused connection | Oct 28, 2022 | No | 72.662 confirmed; 72.842 not confirmed |
| Russia | Soybeans | 0.544 (ending stocks 2023/24) | Mt | Ending stocks; all-grain capacity >166 Mt | PSD ; interfax.ru/russia/946000 | Oct 2026; Feb 14, 2024 | PSD yes | Confirmed |
| Russia | Wheat | 11.688 (ending stocks 2023/24); all-grain capacity >166 | Mt | Ending stocks; Ministry of Agriculture all-grain capacity | PSD ; interfax.ru/russia/946000 | Oct 2026; Feb 14, 2024 | PSD yes | Confirmed |
| Iran | Crude | ≈124 (my derivation: 68 Mb stated as 55% of nameplate) | million bbl | Onshore nameplate implied from Kayrros satellite data; no official figure | energypolicy.columbia.edu/iran-crude-oil-storage-levels-are-rising-... | Apr 28, 2026 | **Yes** | Derived, not stated |
| Iran | Gas | 3.25 | bcm | Sarajeh + Shourijeh D UGS capacity (NIGC CEO via Shana); table holds 3.25 through Mar 2025 | trend.az/business/energy/3568497.html | Mar 14, 2022 | No | Confirmed |
| Iran | Soybeans | 0.430 (ending stocks 2023/24) | Mt | Ending stocks | PSD | Oct 2026 | Yes | Confirmed |
| Iran | Wheat | 21.41 (18.01 long-term + 3.4 short-term) | Mt | Wheat storage capacity (GTC via IRNA) | eghtesadonline.com/en/news/751981/... | Nov 7, 2022 | No | Confirmed |

## Consumption for days-of-use

All conversions to days are mine.

- **US:** refinery crude input in 2024 was 16,225 kb/d (EIA MCRRIUS2). Gas consumption in 2024 was 33,055,901 MMcf (EIA N9140US2). The EIA pages are dated Oct 30, 2026; the values are for 2024. Days of use: SPR about 44 d, commercial about 42 d, gas design about 51 d. US grain use is under China grain below.
- **China:** crude runs in 2023 were 734.78 Mt (NBS, stats.gov.cn/sj/zxfb/202401/t20240116_1946618.html, Jan 17, 2024). The 2017 reserve covers about 19 d. Gas apparent consumption in 2023 was 394.5 bcm (China Energy News, Jun 10, 2024), so design UGS covers about 28 d.
- **Grain** (PSD 2023/24 domestic consumption, Mt; days covered by ending stocks):
  - US: soybeans 65.361 (52 d), wheat 30.18 (229 d)
  - China: soybeans 121.8 (130 d), wheat 153.5 (320 d)
  - Russia: soybeans 6.57 (30 d), wheat 39.0 (109 d)
  - Iran: soybeans 2.705 (58 d), wheat 17.3 (76 d). Iran's wheat capacity equals about 452 d.
- **Russia and Iran oil and gas:** not confirmed from an official source. The Energy Institute data download returned HTTP 403, and I did not retry it. The only fallback was OWID's EI-derived 2023 values, a post-2024 page: oil 2,005 TWh for Russia and 1,050 TWh for Iran; gas 4,598 TWh for Russia and 2,466 TWh for Iran. At about 10 TWh per bcm, that is about 460 and 247 bcm. On that basis Russia's UGS covers about 58 d and Iran's about 5 d.

## Gaps

1. **Crude, Russia and Iran:** no official capacity was confirmed. China has no capacity figure after 2017; the "238 million barrels, nine bases" figure appeared only in a 2026 snippet.
2. **Grain:** no country publishes soybean-only or wheat-only capacity. The US, Russia and China figures are all-grain, and China's >700 Mt was not opened (403).
3. **PSD vintage:** the 2023/24 stocks come from the 2026 download. A WASDE from December 2024 would give a vintage dated 2024 or earlier. The usda.gov copy returned 404; the Cornell ESMIS archive was not tried.
4. **Gazprom:** gazprom.com was unreachable. The 2023 and 2024 figures (72.842 and 73.296 bcm) are from snippets or TASS without a year.
5. **EIA country analysis briefs:** the pages are rendered by JavaScript and the PDF URLs returned 404.

## Recommendation per cell

| Cell | Recommended figure |
|---|---|
| US crude | SPR 714 Mb plus commercial working capacity 683.7 Mb = 1,398 Mb |
| US gas | Design capacity 4,666 Bcf. Use demonstrated peak 4,203 Bcf if "usable" capacity is wanted |
| US soybeans and wheat | Shared NASS capacity of 25.47 bn bu cannot be split by commodity. Either allocate it by each crop's share of Dec 1 stocks, or use a multiple of PSD ending stocks |
| China crude | 37.73 Mt (≈275 Mb, the conversion Reuters uses), labeled as an inventory floor from 2017 |
| China gas | Design working gas, 30 bcm |
| China soybeans and wheat | Ending stocks 43.3 Mt and 134.5 Mt, or a fraction of the >700 Mt capacity once that figure is confirmed |
| Russia crude | Leave open. Look for a Transneft annual report dated 2024 or earlier |
| Russia gas | 72.66 bcm |
| Russia grain | 166 Mt all-grain capacity split by crop share; otherwise ending stocks |
| Iran crude | No figure from 2024 or earlier. Use the post-2024 ≈124 Mb only with the flag, or derive one from days of use |
| Iran gas | 3.25 bcm |
| Iran wheat | 21.41 Mt |
| Iran soybeans | Ending stocks, 0.43 Mt |
