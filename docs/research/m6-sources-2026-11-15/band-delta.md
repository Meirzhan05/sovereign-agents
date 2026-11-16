# Sources for band width, Russia delta, pipeline-gas tau
Searched 2026-11-15. "Confirmed" = I opened the page/file and read the numbers. No archive URLs were used.

## 1. BAND WIDTH (page must be published by 30 Apr 2022)

### Best eligible source (CONFIRMED)
- Title: Oil Market Report - 13 April 2022 (Prices chapter, p. 52 and price table)
- Publisher: International Energy Agency (IEA). Underlying data: Argus Media (stated on the charts).
- Date: 13 April 2022 (printed on every page header; the PDF was opened and its text extracted).
- URL: https://iea.blob.core.windows.net/assets/eb61211f-1248-4a94-b146-e87e13aa067a/-13APR2022_OilMarketReport_.pdf
  (HTML landing page: https://www.iea.org/reports/oil-market-report-april-2022)
- Quote: "reached -$34.85/bbl in the first week of April" (Urals vs North Sea Dated, NWE).
- Table "Urals (NWE) versus North Sea Dated" ($/bbl) and levels, same page set:

| Date 2022 | Dated Brent | Urals NWE | Gap | Gap / Dated |
|---|---|---|---|---|
| 28 Feb | 114.55 | 93.85 | -20.70 | 18.1% |
| 07 Mar | 127.52 | 99.07 | -28.45 | 22.3% |
| 14 Mar | 110.69 | 80.49 | -30.20 | 27.3% |
| 21 Mar | 123.22 | 92.06 | -31.16 | 25.3% |
| 28 Mar | 112.31 | 80.91 | -31.40 | 28.0% |
| 04 Apr | 103.58 | 68.73 | -34.85 | 33.6% |
| 08 Apr | 99.90 | 65.05 | -34.85 | 34.9% |

  March monthly average: gap -28.83 on Dated 118.75 = 24.3%. The reference price is on the same page (the "North Sea Dated" row), so no outside number was needed.
- Largest in this source: 34.9% (8 April 2022). Caveats: Urals NWE is a delivered (CIF) price, so the gap includes freight (the same page says Baltic Aframax rose to $5.37/bbl in March, $6.66/bbl in the first week of April). A FOB-port discount is smaller (see snippet below).

### Other candidates
- S&P Global Platts, "Lured by cheap oil, India becomes largest customer of Russian Urals crude", 3 May 2022. SNIPPET-ONLY (page returned 403). Says Urals CIF Rotterdam hit "minus $39.40/b" vs Dated Brent on 29 April 2022, record low. NOT ELIGIBLE: published 3 May 2022, after the cutoff. Same page: April average Urals CIF Rotterdam $69.89 vs Forties $104.40 (33.1% by those numbers). If Dated Brent was about $105 on 29 April (my estimate, not sourced), the gap is about 37%. URL: https://www.spglobal.com/energy/en/news-research/latest-news/crude-oil/050322-lured-by-cheap-oil-india-becomes-largest-customer-of-russian-urals-crude
- Platts via Hellenic Shipping News, "Russian Urals crude falls 93 cents/b on day to record low discount to Dated Brent", 23 March 2022. CONFIRMED (opened). Urals CIF Rotterdam = Dated Brent minus $30.99/b (record). No price levels on the page. https://www.hellenicshippingnews.com/russian-urals-crude-falls-93-cents-b-on-day-to-record-low-discount-to-dated-brent/
- Platts, 4 March 2022: "Russian NWE Urals ... fresh record discount of Dated Brent minus $27.87/b". SNIPPET-ONLY (title only; 403). https://www.spglobal.com/commodity-insights/en/news-research/latest-news/crude-oil/030422-russian-nwe-urals-crude-assessed-5645b-lower-at-fresh-record-discount-of-dated-brent-minus-2787b
- Bloomberg, 3 March 2022: Trafigura offered Urals at $22.70 below Dated Brent. SNIPPET-ONLY (via search summary). https://www.bloomberg.com/news/articles/2022-03-03/oil-trader-trafigura-offers-russia-urals-at-new-record-discount
- Reuters calculation, FOB Primorsk April-loading: discount "$15-$17" vs Dated, narrowed from $24-27 in late March. SNIPPET-ONLY (via search summary; original page not opened). Shows the FOB gap is about half the delivered gap. Share is about 15-17% at Dated near $100-105.
- NOT ELIGIBLE (published after April 2022, only for context): PIIE, Gornostay, 30 Aug 2022: "$35 per barrel cheaper than Brent ... 34 percent" in early April; 39% on 1 Aug 2022 (CONFIRMED, opened). https://www.piie.com/research/piie-charts/2022/discounted-russian-oil-prices-have-started-recovering-maintaining-moscows . BOFIT Weekly Review 21/2022, 25 May 2022: April average gap "30-35 dollars" (CONFIRMED). https://www.bofit.fi/en/monitoring/weekly/2022/vw202221_3/
- Iran: I found no page by April 2022 with an Iranian discount. Only later Reuters items (about $10/bbl discount to ICE Brent in China in 2022, about $13 in Aug 2023; SNIPPET-ONLY). At $10 on about $100 that is about 10%, far below Urals. Not eligible and not binding.
- US WTI vs Brent: IEA table above shows WTI Houston vs North Sea Mth1 of -2.59 to -11.03 (on Brent about 100 to 127): under 9%. Not binding.

### Verdict on band width
The largest eligible discount of any of the four countries' exports is Urals NWE vs Dated Brent at 34.9% on 8 April 2022 (IEA, 13 April 2022). It is a delivered price; the FOB-port discount (Reuters snippet) is about 15-17%. ±30% does NOT cover 34.9% on the delivered measure. It covers the FOB measure and every non-Russian case. Options:
- Keep ±30% and say plainly that it is below the delivered record (34.9%) but above the FOB record (about 17%). The simulation's prices are at the seller's port, so the FOB reading is the matching one.
- Widen to ±35% or ±40% (steps of 17.5% or 20%) if the rule must cover the largest published delivered discount. 35% would just cover 34.9%; 40% covers the 37% estimate from the 3 May Platts item (which is not eligible).
Recommendation: if the pre-registered rule is "largest discount on a page by April 2022", the honest answer is 34.9%, so round up to ±35% (5 points 0.65, 0.825, 1.00, 1.175, 1.35) or ±40% (0.60, 0.80, 1.00, 1.20, 1.40). If the FOB-vs-delivered distinction is accepted, ±30% stands with the caveat recorded.

## 2. RUSSIA delta (pages by Dec 2024)

Reference series used for Brent: monthly Europe Brent spot, EIA data via FRED series MCOILBRENTEU (downloaded CSV, CONFIRMED): https://fred.stlouisfed.org/graph/fredgraph.csv?id=MCOILBRENTEU
(EIA/FRED publishes with a lag; the 2024 values were all published by Jan 2025 - the Dec 2024 value on about 6 Jan 2025 - but I did not verify the exact publication dates.)

Urals series: Russian Ministry of Economic Development monthly "average level of Urals price" for the oil-tax (NDPI), as reported by Interfax.
- Interfax, "Минэкономразвития назвало цену Urals в декабре для расчета НДПИ - $63,44/баррель", 9 January 2025, 18:09 Moscow. CONFIRMED. Lists Apr-Dec 2024. https://www.interfax.ru/business/1002148
- MinEc, "О среднем уровне цены нефти сорта «Юралс» за март 2024 года": 70.34 USD/bbl. CONFIRMED (mirror, publication date not shown). https://rulaws.ru/acts/Informatsiya-Minekonomrazvitiya-Rossii-solt-buehecde/ . Feb 2024 = 69 (SNIPPET-ONLY; Jan 2024 not found).
- Interfax 9 Jan 2025, "Дисконты Urals в декабре снизились на $0,3-0,55/баррель", Argus data. CONFIRMED. Dated Brent (NSD) Dec avg $73.78; Urals FOB Primorsk discount $12.90 (price $60.88); Nov $13.20 on NSD $74.25; Urals DAP Shandong +$0.03 premium. https://www.interfax.ru/business/1002091
- Interfax, 9 Jan 2024, Dec 2023: Urals $64.23 vs North Sea Dated $77.88; "дисконт 17,53%". CONFIRMED (prior-year comparator, 17.5%). https://www.interfax.ru/business/939395
- Rigzone/Bloomberg, 13 Jan 2025: 2024 average Urals tax price $67.6; discount "narrowed". CONFIRMED (no number for the discount). https://www.rigzone.com/news/wire/russias_budget_oil_revenue_spiked_by_almost_a_third_in_2024-13-jan-2025-179299-article/

Monthly discount (tax price vs FRED Brent; computed by me, share = 1 - Urals/Brent):

| 2024 | Urals | Brent | $ gap | share |
|---|---|---|---|---|
| Mar | 70.34 | 85.41 | 15.07 | 17.6% |
| Apr | 74.98 | 89.94 | 14.96 | 16.6% |
| May | 67.37 | 81.75 | 14.38 | 17.6% |
| Jun | 69.58 | 82.25 | 12.67 | 15.4% |
| Jul | 74.01 | 85.15 | 11.14 | 13.1% |
| Aug | 72.07 | 80.36 | 8.29 | 10.3% |
| Sep | 63.57 | 74.02 | 10.45 | 14.1% |
| Oct | 64.72 | 75.63 | 10.91 | 14.4% |
| Nov | 63.48 | 74.35 | 10.87 | 14.6% |
| Dec | 63.44 | 73.86 | 10.42 | 14.1% |

Means: Jul-Dec 2024 = 13.4% (ratio of sums 13.4%); Oct-Dec = 14.4%; Mar-Dec = 14.8%. Port-level Argus FOB Primorsk in Dec 2024: 12.90/73.78 = 17.5%; Nov: 13.20/74.25 = 17.8%.

Recommendation: delta = 0.14 (share of W), from the Jul-Dec 2024 warm-up mean of the Ministry tax-price discount (13.4%), rounded; Oct-Dec gives 14.4%, so 0.14 sits in the middle. Caveats to record: (a) The tax price is a blend of port and delivered quotes (Dec 2024 tax price $63.44 sits between FOB Primorsk $60.88 and DAP India $70.26), so part of this gap is freight, which the model's tau also removes: some double counting is possible. (b) If the seller's netback is the port price, the Argus FOB discount (17.5%) minus tau (about 3-5%) is about 13-14%, consistent with 0.14. (c) The values used W = Brent spot, not Dated Brent; the difference is under 1 point. (d) From Jan 2025 the Ministry changed the Urals tax-price method (Interfax 929088, "Минфин предложил новый расчет цены Urals"), irrelevant for the 2024 warm-up.

## 3. PIPELINE GAS tau (basis by Dec 2024)

No page was found that publishes a pipeline-gas CIF/FOB margin directly. Candidates:

1. Vakulenko, S., "Can China compensate Russia's losses on the European gas market?", Carnegie Russia Eurasia Center, 1 Jun 2023. CONFIRMED. Transport cost for Power of Siberia 2 "calculated at $97 per 1,000 cubic meters" against estimated revenue $170/1000 m3, netback about $73. URL: https://carnegieendowment.org/russia-eurasia/politika/2023/05/can-china-compensate-russias-losses-on-the-european-gas-market?lang=en . Share: 97/170 = 57%; half = 28%. Upper bound only: it is a full-cost figure (includes capital recovery) for a new 50 bcm line, not a customs-style margin. Not recommended for tau.
2. Lelyveld, M., "China Pays High Price for Russian Gas", Radio Free Asia, 1 May 2020. CONFIRMED. Power of Siberia average customs price $203/1000 m3 (Jan-Feb 2020) from Russian and Chinese customs. No transport figure, but shows the Russian-China pipeline price is struck at the border (Heihe), so a CIF/FOB gap there is near zero. URL: https://www.rfa.org/english/commentaries/energy_watch/russian-gas-05012020114326.html
3. Kaufmann and Feizlmayr (ILF Consulting), Oil & Gas Journal, 8 Mar 2004, "Analysis pegs pipeline ahead of LNG for Caspian area gas to China". CONFIRMED. Land pipeline Turkmenistan-Shanghai 6,300 km, "$1.43/MMbtu" transport cost; excludes transit fees. Old; delivered price not given. URL: https://www.ogj.com/general-interest/economics-markets/article/17231460/analysis-pegs-pipeline-ahead-of-lng-for-caspian-area-gas-to-china . Rough rate: 1.43/6.3 = $0.23/MMBtu per 1,000 km. Against $203/1000 m3 = about $5.75/MMBtu: 4% per 1,000 km, so about 2% half-spread per 1,000 km.
4. Stanford course page (student-authored) "LNG and Pipelines as Methods for Transporting Natural Gas": about $0.5/MMBtu per 1,000 km onshore. SNIPPET-ONLY, weak source. http://large.stanford.edu/courses/2024/ph240/swami2/
5. OIES NG 195 (Fulwood, Oct 2024): opened, text extracted; no pipeline tariff figures found. Not useful.

Recommendation for tau (pipeline gas): the only defensible reading is that Russia-China pipeline gas is priced at the border, where CIF is about FOB, and the Central Asia routes add a few percent for transit. Use a small provisional tau of about 0.02-0.05 (candidate 3: about 2% per 1,000 km half-spread), labelled "no pair; sourced only to an engineering estimate and a border-pricing argument". Do not use the 28% Carnegie figure. If the owner wants a number grounded in trade data, the missing basis is a Comtrade pair such as China imports from Kazakhstan/Uzbekistan against their own exports; I could not retrieve that here.
