# ADR 0045 source recheck and gap fill (run Nov 15, 2026)

Method: I opened each page with a fetch tool (or curl for files) on Nov 15, 2026. "Confirmed" = I opened the page and the figure is on it. "Snippet" = seen only in a search result. Archive access: WebFetch cannot open web.archive.org, but curl can.
Local copies: a local folder (not in the repository) (subfolders n, x, w, psd, eia, t).

## A. Recheck of the table in docs/research/m6-storage-capacity-sources.md

| Cell | Figure in note | Result | What I saw on the page |
|---|---|---|---|
| US crude, SPR | 714 Mb | CONFIRMED (figure); page date is post-2024 | energy.gov/ceser/strategic-petroleum-reserve, "last updated March 26, 2026": "authorized storage capacity of 714 million barrels". Figure is long-standing, but the page is a 2026 page (TM1 flag). |
| US crude, commercial | 135.1 + 548.6 = 683.7 Mb, Mar 31 2024 | CONFIRMED | eia.gov/petroleum/storagecapacity/crudeoilstorage.xlsx, opened sheet 1 (US). Last column (Excel date serial 45352, i.e. March 2024): refinery working capacity 135,125; tank and underground working capacity 548,623; sum 683,748 (thousand bbl). HTTP Last-Modified header Aug 27, 2024 (the file was re-posted after the May 31, 2024 release; last column is still March 2024). Column header is 2024-03-01 as a month label, not "Mar 31". |
| US gas | 4,666 design; 4,203 demonstrated peak Bcf | CONFIRMED | eia.gov/naturalgas/storagecapacity/archive/2024/index.php: released April 30, 2024, data November 2023, Lower 48: design 4,666 Bcf, demonstrated peak 4,203 Bcf (peaks Dec 2018 to Nov 2023). |
| US grain capacity (NASS) | on-farm 13,592 M bu, off-farm 11,875.9 M bu, Dec 1 2023 | CONFIRMED, but the URL in the note is dead | The note's URL (esmis.nal.usda.gov/.../grst0124.txt) returns 404. Working URL: https://esmis.nal.usda.gov/sites/default/release-files/xg94hp534/vd66xk611/8910md65d/grst0124.txt . "Released January 12, 2024". Table: United States on-farm 13,592 (1,000 bu region table; text "13.6 billion bushels"); off-farm 11,875,900 (thousand bu; text "11.9 billion bushels on December 1, 2023"). |
| US crude runs 2024 / gas use 2024 | 16,225 kb/d; 33,055,901 MMcf | CONFIRMED, post-2024 pages | EIA MCRRIUS2 and N9140US2, release Oct 30, 2026. Same pages give 2023: crude input 15,967 kb/d; gas consumption 32,591,944 MMcf. Use the 2023 values if the rule is "describes 2023 or earlier"; these are on a post-2024 page either way. |
| China crude | 37.73 Mt end-Jun 2017, nine bases | CONFIRMED (secondary) | China Daily (Xinhua), https://www.chinadaily.com.cn/a/201801/03/WS5a4c31aba31008cf16da4c43.html , Jan 3, 2018: 37.73 million tons, NBS, nine bases. MarketScreener copy, Jan 2, 2018: same, "up 13.5%". The original NBS/gov.cn page was not opened. |
| China crude phase one | 16.4 million m3 | CONFIRMED | chinaenergyportal.org/eight-additional-oil-stockpile-bases-built/, Nov 20, 2014: phase one, four bases, 16.4 million m3, about 12.43 Mt. |
| China crude runs 2023 | 734.78 Mt | CONFIRMED | stats.gov.cn/sj/zxfb/202401/t20240116_1946618.html, Jan 17, 2024: "73,478 ten-thousand tonnes", up 9.3%. |
| China gas UGS | >30 bcm design; 23 peak shaving | CONFIRMED | paper.people.com.cn/zgnyb/html/2024-06/17/content_26065080.htm, China Energy News, Jun 17, 2024: "设计总工作气量超300亿立方米，形成调峰能力230亿立方米"; 33 sites (29 depleted reservoirs, 4 salt caverns), end-2023. |
| China gas use 2023 | 394.5 bcm | CONFIRMED on a secondary page; the cited China Energy News page (Jun 10, 2024) not opened | qianzhan.com/analyst/detail/220/240430-626c8260.html, Apr 30, 2024: "全国天然气表观消费量3945.3亿立方米" citing NDRC. A People's Daily page citing CNPC gives 391.7 bcm (different basis). |
| China soybean and wheat stocks, use | 43.311 / 134.523 Mt; use 121.8 / 153.5 | CONFIRMED against PSD (Nov 10, 2026 file) | Computed from psd_oilseeds.csv and psd_grains_pulses.csv, market year 2023. See WASDE Dec 2024 for the 2024-vintage values below. |
| China all-grain capacity >700 Mt | snippet only | NOW CONFIRMED (see B4) | |
| Russia gas | 72.662 bcm (2022/23) | CONFIRMED | Interfax, https://www.interfax.com/newsroom/top-stories/84386/ , Oct 28, 2022: 72.662 bcm "operating reserve ... at the start of the 2022/2023 offtake season" (73.859 incl. Belarus, Armenia). gazprom.com refused the connection (ECONNREFUSED) when retried. |
| Russia gas 72.842 (2023/24) | not confirmed | SNIPPET ONLY, Gazprom's own release quoted by search | Gazprom Oct 2023 release (gazprom.com/press/news/2023/october/article568751), quoted in a search result: "brought the working gas inventories ... to the level of 72.842 billion cubic meters. This is an absolute record". Page itself unreachable. Also snippet: 73.034 bcm for 2024/25 (Interfax, Nov 2, 2024). |
| Russia grain capacity | >166 Mt | CONFIRMED | interfax.ru/russia/946000, Feb 14, 2024: "более 166 млн тонн"; stated by Olga Polozyukova, deputy director, Ministry of Agriculture, at the Elevators of Russia 2024 conference. |
| Russia soy / wheat | ending stocks 0.544 / 11.688 Mt; use 6.57 / 39.0 | CONFIRMED against PSD; wheat also on WASDE Dec 2024 (11.69; 39.00). Russia soybeans are not on WASDE (see C). | |
| Iran gas UGS | 3.25 bcm | CONFIRMED | trend.az/business/energy/3568497.html, Mar 14, 2022: table holds 3.25 from Mar 2021 through Mar 20, 2025, then 5.5 (2025/26), 6 (2026/27). Body states capacity "will reach 6 billion cubic meters in 5 years". |
| Iran wheat | 21.41 Mt (18.01 + 3.4) | CONFIRMED | eghtesadonline.com/en/news/751981/, Nov 7, 2022: "with a capacity of 18.01 million tons of wheat for long-term periods"; short-term 3.4; total 21.41. |
| Iran soy, wheat use/stocks | soy 0.430 stock, 2.705 use; wheat use 17.3 | CONFIRMED against PSD. PSD also gives Iran wheat ending stocks 3.586 Mt (2023/24). | |
| Iran crude | about 124 Mb (derived, 2026) | NOT RE-OPENED. Page is post-2024 and the ADR does not use it. | |

PSD downloads read on Nov 15, 2026 (file timestamp Nov 10, 2026), market year 2023 (the 2023/24 season):
Wheat ending stocks / domestic use (1,000 MT): US 18,954 / 30,180; China 134,523 / 153,500; Russia 11,688 / 39,000; Iran 3,586 / 17,300.
Soybean ending stocks / domestic use: US 9,319 / 65,361; China 43,311 / 121,800; Russia 544 / 6,570; Iran 430 / 2,705.

### Differences found in A
- The NASS URL in the note returns 404; use the URL above.
- The SPR page date is Mar 26, 2026 (the note said "undated, seen 2026").
- PSD (2026 vintage) differs from WASDE Dec 2024 for US soybean domestic use: PSD 65.361 Mt, WASDE 65.59 Mt. US wheat use: PSD 30.18, WASDE 30.16. China wheat ending stocks: PSD 134.523, WASDE 134.50. US soy ending stocks: PSD 9.319, WASDE 9.31. All others agree to the WASDE rounding.

## B. Gaps

### B1. Russia domestic natural gas consumption
- Best figure on a 2024 page: **495.60 bcm in 2023** (GECF, reported by Trend). URL https://www.trend.az/business/energy/3984439.html , dated Dec 20, 2024 (article date). Quote: "hitting a record high of 495.60 billion cubic meters (bcm) in 2023". Confirmed (I opened the page). Page is a news relay of a GECF annual report, not the GECF page itself. The GECF ASB 2024 summary page (https://www.gecf.org/Events-Conferences/Events-HH/ArticleID/315/ASB-2024-Edition-8-Executive-Summary , Dec 18, 2024) confirms only the growth: Russia "+9.18 Bcm" in 2023.
- Second figure: **500 bcm in 2023**, Ministry of Energy, in Profile.ru, https://profile.ru/economy/truba-zovet-kak-budet-razvivatsya-vnutrennij-rynok-gaza-v-rossii-1622742/amp/ , Nov 18, 2024. Quote: "с 500 млрд кубометров в 2023 году". Confirmed (Ministry attributed by the newspaper, not the ministry page).
- Other: Statista snippet 453 bcm (Energy Institute basis, paywalled; not opened). These differ by about 10%; the 453 value is the Energy Institute series, the 496/500 values are GECF/Ministry.
- Days: 72.66 / 495.6 x 365 = about 53.5 days (about 53.0 on 500 bcm; 72.842 gives 53.6).

### B2. Iran domestic natural gas consumption
- **Over 249 bcm for the Iranian year 1402 (Mar 21, 2023 to Mar 19, 2024)**. Saeed Aghli, head of the Dispatching Department, National Iranian Gas Company, via IRNA, in Tehran Times, https://www.tehrantimes.com/news/496664/Tehran%20Times , Apr 3, 2024. Quote: "over 249 billion cubic meters of natural gas was consumed". Breakdown: 119 households/commercial/small industry, 51 major industries, 79 power plants. Confirmed.
- **8.9 Tcf (about 252 bcm) in calendar 2023**, EIA Country Analysis Brief: Iran, "Last Updated: October 10, 2024", PDF https://www.eia.gov/international/content/analysis/countries_long/Iran/pdf/Iran%20CAB%202024.pdf . Quote: "natural gas consumption averaged 8.9 Tcf in 2023". Confirmed (read the PDF text locally). Note: the brief says "Iran lacks sufficient storage to meet variable seasonal demand".
- Earlier years: 242 bcm for the year to Mar 20, 2023 (NIGC via IMNA, Apr 4, 2023, https://en.imna.ir/news/652231/IMNA ; confirmed).
- Not usable: the Tehran Times piece "about 245 bcm" is dated Mar 8, 2025. A GECF-derived growth of "+6.36 Bcm, 2.4%" on the ASB 2024 page implies about 271 bcm for 2023, which disagrees with both official and EIA values; I did not find a GECF level.
- Days: 3.25 / 249 x 365 = about 4.8 days (4.7 days on 252 bcm).
- The Energy Institute Statistical Review 2024 PDF and BP review PDFs: curl returned HTTP 403 (not bypassed).

### B3. Transneft crude oil tank capacity
- **More than 24 million m3 for crude and oil products.** Argus Media, https://www.argusmedia.com/en/news-and-insights/latest-market-news/2201257-transneft-rasshirit-moshchnosti-dlya-hraneniya-nefti-i-nefteproduktov , Mar 31, 2021. It is Transneft's investor presentation, cited by First Vice President Maxim Grishanin. Quote: "более 24 млн м³" (current capacity of tanks for oil and oil products). Confirmed. Includes products, not crude only. Subsidiaries: Druzhba about 3, Sibir 3.3, Baltika 1.3 million m3 (from the same search summary, not separately opened).
- Official-site archive: Wayback snapshot of en.transneft.ru/about/ dated Jan 25, 2015, http://web.archive.org/web/20150125052245/http://en.transneft.ru/about/ , "Transneft, JSC in figures": "More than 22 M cubic meters of storage tanks". Confirmed with curl.
- I found no 2022 to 2024 annual-report total. A TASS item (https://tass.com/economy/1730173, dated "January 9", year not shown, content is 2023 results) says Transneft built or upgraded 42 tanks in 2023 with 885,000 m3. That is added capacity, not the total. en.transneft.ru snapshots from 2024 in the Wayback index exist only for ".well-known" and root files, not for "about".
- Days (my arithmetic): 24 million m3 = about 151 million bbl. Russia primary refining 2023 was 275 Mt (B5), about 5.5 mb/d, so about 27 days of runs. The tank figure covers oil pipelines and storage, not refinery storage, and includes products; treat it as an upper bound for crude.

### B4. China all-grain storage capacity
- **More than 700 million tonnes by end of 2023**, up 36% since 2014. National Food and Strategic Reserves Administration official, reported by Xinhua/CGTN. CGTN, https://news.cgtn.com/news/2024-06-02/China-s-grain-storage-capacity-exceeded-700-mln-tonnes-by-end-of-2023-1u6DftF9Dbi/p.html , Jun 2, 2024. Quote: "over 700 million tonnes by the end of 2023". Confirmed (opened). Also about 200 Mt low-temperature or near-low-temperature capacity. The official is unnamed on this page. world-grain.com (HTTP 403) not opened; ukranews and China Daily copies seen only as search results.

### B5. Crude domestic use
- Russia: **275 Mt of primary refining in 2023, +1.1%**, Deputy PM Alexander Novak's presentation, reported by TASS, https://tass.com/economy/1749405 , dated "February 20" with no year on the page (it refers to 2024 targets, so Feb 2024). Confirmed. In Nov 2023 the Energy Minister cited 272 Mt for 2022 (Interfax, search result, not opened). Convert: 275 Mt x about 7.33 bbl/t = about 2,016 Mb, about 5.5 mb/d.
- Iran: no refinery-run figure found on a 2024 or earlier page. EIA Country Analysis Brief, Oct 10, 2024: oil consumption (petroleum, not refinery runs) "record high of 2.2 million b/d in 2023"; crude distillation capacity "2.1 million b/d" at the start of 2024; condensate splitters 0.6 mb/d. OPEC ASB 2024 summary (search result only): refining capacity 2,237 kb/d. Use 2.1 mb/d capacity as an upper bound for runs if needed.

## C. WASDE vintages (Cornell/ESMIS)

The Cornell collection page https://usda.library.cornell.edu/concern/publications/3t945q76s is now served by the ESMIS site. The listing is https://esmis.nal.usda.gov/publication/world-agricultural-supply-and-demand-estimates?page=N (pages 0 to about 70). The listing leaves out some editions, so for two editions I used URLs from a search. The old usda.gov/oce/commodity/wasde URLs return 404. Base for all URLs: https://esmis.nal.usda.gov/sites/default/release-files/3t945q76s/ . Every file below returned HTTP 200 and is the full text report. I downloaded each .txt and read its header.

| Edition | Report no. | TXT URL (after the base) | Other formats |
|---|---|---|---|
| Jun 2021 (Jun 10) | WASDE-613 | kh04fk547/3197zh727/latest.txt | file is named "latest.txt", not wasde0621.txt; PDF/XLS URLs not found |
| Jul 2021 (Jul 12) | WASDE-614 | b2774s581/hx11zc10z/latest.txt | same; PDF/XLS not found |
| Aug 2021 | WASDE-615 | 9019t127d/v405t727t/wasde0821.txt | pdf 9019t127d/ft849n815/wasde0821.pdf ; xls 9019t127d/4q77gp366/wasde0821.xls |
| Sep 2021 | WASDE-616 | gf06h129z/c247fr540/wasde0921.txt | pdf gf06h129z/g158cg441/wasde0921.pdf ; xls gf06h129z/f4753g376/wasde0921.xls |
| Oct 2021 | WASDE-617 | cc08jf37b/6d570x89h/wasde1021.txt | pdf cc08jf37b/vx022d918/wasde1021.pdf ; xls cc08jf37b/3t946p593/wasde1021.xls |
| Nov 2021 | WASDE-618 | wp989j89k/t148gj30v/wasde1121.txt | pdf wp989j89k/bk129b79p/wasde1121.pdf ; xls wp989j89k/jq086k183/wasde1121.xls |
| Dec 2021 | WASDE-619 | m039m632s/td96m352w/wasde1221.txt | pdf m039m632s/r781xh99m/wasde1221.pdf ; xls m039m632s/ht24xk577/wasde1221.xls |
| Jan 2022 | WASDE-620 | pv63h1937/s1785p515/wasde0122.txt | pdf pv63h1937/n009x4613/wasde0122.pdf ; xls pv63h1937/4t64hq040/wasde0122.xls |
| Feb 2022 | WASDE-621 | w0893f10d/2514pn640/wasde0222.txt | pdf w0893f10d/8p58qg12k/wasde0222.pdf ; xls w0893f10d/bc387n603/wasde0222.xls |
| Mar 2022 | WASDE-622 | fj237573x/4b29c983s/wasde0322.txt | pdf fj237573x/gh93j268p/wasde0322.pdf ; xls fj237573x/9019t611j/wasde0322.xls |
| Apr 2022 | WASDE-623 | jw828h37k/qn59r7817/wasde0422.txt | pdf jw828h37k/5q47ss31q/wasde0422.pdf ; xls jw828h37k/37721h04z/wasde0422.xls |
| Dec 2024 (Dec 10, revised) | WASDE-655 | rb690665c/kw52m4691/wasde1224v2.txt | The file is "v2", a revised release (changed U.S. sugar beginning stocks per the PDF note). usda.gov copy: https://usda.gov/oce/commodity/wasde/wasde1224v2.pdf (from search; not opened). Original wasde1224.txt and xls siblings not found in the listing. |

The headers I read confirm the report numbers and dates ("WASDE - 613 - 8 June 2021" ... "WASDE - 655 - 8 December 2024"). Release folders for Jun/Jul 2021 may also hold wasde0621.* files; I found only latest.txt in them.

### What the world tables carry (same in all 12 editions)
Search of every file for "Iran": zero hits in all 12.
- **Wheat table (World Wheat Supply and Use):** United States, China, Russia are listed individually, plus EU, Ukraine, Canada, Australia, Argentina, India, Kazakhstan and others. Columns: beginning stocks, production, imports, feed, total domestic use, exports, ending stocks. **Russia wheat: yes**, all seven attributes. **Iran wheat: no** (Iran is inside "Sel. Mideast" only).
- **Soybean table (World Soybean Supply and Use):** United States, China, Brazil, Argentina, others. Columns: beginning stocks, production, imports, crush, total domestic use, exports, ending stocks. **Russia soybeans: no. Iran soybeans: no.**
- Hence for Russia soybeans and Iran soybeans and wheat, the only USDA source is PSD (or a country source). A PSD vintage of 2024 or earlier was not found. The PSD site serves only the current download, which is dated Nov 10, 2026.
- Layout: each file shows prior years in full, and the current projection year as month-pair rows ("Mar" and "Apr" rows) in the "(Contd.)" part of each table.

Values readable in the Dec 2024 edition (2023/24 estimate, Mt): US wheat ending stocks 18.95, total use 30.16; China wheat 134.50 and 153.50; Russia wheat 11.69, total domestic 39.00, exports 55.50, imports 0.30; US soybeans ending stocks 9.31, domestic 65.59; China soybeans 43.31 and 121.80.
Russia wheat 2020/21 estimate, by edition (end stocks / exports): Jun to Jul 2021 12.03 / 38.50; Aug to Dec 2021 11.98 / 38.50; Jan to Apr 2022 11.38 / 39.10 (imports 0.45 in Jun and Jul, 0.40 after).
Dec 2024 edition also has 2022/23: Russia wheat ending stocks 14.39, domestic 41.00, exports 49.00.

## Summary of what remains unconfirmed or open
- Gazprom pages are unreachable from here (connection refused); 72.842 bcm is a search quote only.
- Cornell listing lacks Jun/Jul 2021 PDF/XLS and the original wasde1224 files.
- No 2024-or-earlier PSD for Iran/Russia soybeans or Iran wheat.
- Iran crude: no capacity and no refinery-run figure on a 2024-or-earlier page (EIA Oct 2024 gives distillation capacity and consumption).
- China crude: original NBS 2017 release not opened; secondary relays only.
