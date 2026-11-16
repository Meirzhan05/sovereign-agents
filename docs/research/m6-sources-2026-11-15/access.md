# Sources for the ADR 0042 access table (all dated on or before 2024-12-31)

Method: I downloaded each EIA PDF with curl and extracted its text with pypdf. "Confirmed" means I read the text myself.
Dates come from the "Last Updated" line on the page and the PDF CreationDate metadata. The Wayback Machine was "Temporarily Offline" during this work, so I used no archive URLs.
Several 2025 EIA briefs exist (China-2025.pdf, Russia CAB_2025.pdf). They are dated after Dec 2024 and I did not use them.

## Item 1. No pipeline-gas trade between US-China, Iran-China, US-Russia, US-Iran, Russia-Iran

Method: each country's brief lists its complete set of pipeline links. The partner is absent from the list. No page states "no pipeline between X and Y" in those words. This is support by complete listing, not by explicit denial.

| Country | URL | Title | Publisher | Date (how) | Supporting statement | Status |
|---|---|---|---|---|---|---|
| Iran | https://www.eia.gov/international/content/analysis/countries_long/Iran/pdf/Iran%20CAB%202024.pdf | Country Analysis Brief: Iran | US EIA | Oct 10, 2024 ("Last Updated" line; PDF CreationDate 2024-10-10) | "Iran ... trades all of its natural gas via pipelines with neighboring countries." Partners named: Türkiye, Iraq, Armenia, Azerbaijan, Turkmenistan. China, US and Russia are not named. | Confirmed (opened, full text) |
| Iran (2021, covers dev window) | https://www.eia.gov/international/content/analysis/countries_long/Iran/archive/pdf/iran_2021.pdf | Country Analysis Brief: Iran (July 2021) | US EIA | Jul 16, 2021 ("Last Updated"; CreationDate 2021-07-16) | "Iran exports natural gas by pipeline to Turkey, Armenia, Azerbaijan, and Iraq, and it receives imports from Azerbaijan." | Confirmed |
| Iran (2019) | https://www.eia.gov/international/content/analysis/countries_long/Iran/archive/pdf/iran_2019.pdf | Country Analysis Brief: Iran (Jan 2019) | US EIA | Jan 7, 2019 | Same sentence as the 2021 brief (plus imports from Turkmenistan). | Confirmed |
| China (2020) | https://www.eia.gov/international/content/analysis/countries_long/China/archive/pdf/china_2020.pdf | Country Analysis Brief: China | US EIA | Sep 30, 2020 ("Last Updated"; CreationDate 2020-09-29) | Pipeline imports are "from Central Asia and Burma" plus Russia (Power of Siberia, from Dec 2019). Mostly Turkmenistan. No US or Iran pipeline. | Confirmed |
| China (2024) | https://www.eia.gov/todayinenergy/detail.php?id=62804 | China's natural gas consumption, production, and imports all increased in 2023 | US EIA, Today in Energy | Aug 14, 2024 (date on page) | Imports arrive "by pipeline and as liquefied natural gas"; pipeline growth "mainly from Russia via the Power of Siberia 1". It does not list every supplier. | Confirmed (opened; weaker, partial list) |
| China (2022) | https://www.eia.gov/todayinenergy/detail.php?id=56680 | China's natural gas consumption and LNG imports declined in 2022 | US EIA, Today in Energy | Jun 1, 2023 | Pipeline imports up 8% in 2022 "mainly because of increased flows from Russia via the Power of Siberia". | Confirmed (partial) |
| Russia (2021, dev window) | https://www.eia.gov/international/content/analysis/countries_long/Russia/archive/pdf/russia_2021.pdf | Country Analysis Brief: Russia | US EIA | Dec 13, 2021 ("Last Updated"; CreationDate 2021-12-15) | Its gas pipelines section lists Nord Stream 2, TurkStream (to Turkey) and Power of Siberia (to China, "the first natural gas pipeline to deliver Russia's natural gas exports to China"). The word "Iran" does not appear in the brief. | Confirmed |
| Russia (2022 exports) | https://www.eia.gov/todayinenergy/detail.php?id=55021 | Europe is a key destination for Russia's energy exports | US EIA, Today in Energy | Dec 20, 2022 | "84% of Russia's exported natural gas arrived ... by pipeline"; main destinations Germany, Turkey, Italy, Belarus, France; China and Japan in the top 10. No US or Iran. | Confirmed |
| United States | https://www.eia.gov/todayinenergy/detail.php?id=63244 | U.S. net natural gas exports remain flat in the first half of 2024 | US EIA, Today in Energy | Sep 25, 2024 (date on page) | "The United States trades natural gas by pipeline with Canada and Mexico and as LNG with more than 40 countries." | Confirmed (opened) |
| United States (alt.) | https://www.eia.gov/todayinenergy/detail.php?id=61823 | The United States exported a record volume of natural gas in 2023 | US EIA, Today in Energy | Apr 15, 2024 | Pipeline exports go to Canada (2.8 Bcf/d) and Mexico (6.1 Bcf/d); pipeline imports "primarily ... from Canada". | Confirmed |

Pair-by-pair coverage:
- US-China: China brief (no US pipeline) and US page (pipeline trade only with Canada and Mexico). Both confirmed. Supported.
- Iran-China: Iran 2024 brief (all gas by pipeline to neighbours, China not one) and China 2020 brief (pipeline suppliers are Central Asia, Burma, Russia). Supported.
- US-Russia: US page (Canada and Mexico only) and Russia 2021 brief (pipelines go to Europe, Turkey, China). Supported.
- US-Iran: US page and Iran brief. Supported.
- Russia-Iran: Iran brief (neighbours: Türkiye, Iraq, Armenia, Azerbaijan, Turkmenistan) and Russia 2021 brief (no Iran). Supported by absence only.

Caveat: Russia and Iran do not border each other by land. Some swap or transit schemes were discussed in the news. I found none in these briefs.

## Item 2. Iran has no LNG export (no liquefaction plant operating)

| URL | Title | Publisher | Date (how) | Supporting statement | Status |
|---|---|---|---|---|---|
| https://www.eia.gov/international/content/analysis/countries_long/Iran/pdf/Iran%20CAB%202024.pdf | Country Analysis Brief: Iran | US EIA | Oct 10, 2024 | "Iran ... trades all of its natural gas via pipelines with neighboring countries." The text of the 21-page brief contains no occurrence of "LNG" or "liquefied natural gas" (I searched it). | Confirmed. Implicit support: no explicit sentence "Iran has no LNG". |
| https://www.eia.gov/international/content/analysis/countries_long/Iran/archive/pdf/iran_2021.pdf | Country Analysis Brief: Iran (2021) | US EIA | Jul 16, 2021 | Natural gas trade is described only by pipeline; the text has no LNG mention. | Confirmed (implicit) |
| https://igu.org/news/press-release-2024-world-lng-report/ | Press release: 2024 World LNG Report | International Gas Union | 26 Jun 2024 (date on page) | The report "connects 20 exporting with 51 importing markets". Iran is not mentioned on the page. | Confirmed that page was opened. Very weak: a press release does not list exporters. |

I did not obtain the GIIGNL Annual Report 2024 or the IGU report PDF itself. The mirror I tried returned HTTP 403.
News and project trackers (Natural Gas News, Global Energy Monitor, Iran International) report Iran's LNG projects as stalled or unbuilt. I saw them only in search snippets, and they are not official. I did not use them.

## Item 3. Iran's crude exports go almost entirely to China before 2025

| URL | Title | Publisher | Date (how) | Supporting statement | Status |
|---|---|---|---|---|---|
| https://www.eia.gov/international/content/analysis/countries_long/Iran/pdf/Iran%20CAB%202024.pdf | Country Analysis Brief: Iran | US EIA | Oct 10, 2024 | "China took nearly 90% of Iran's crude oil and condensate exports in 2023." Also: all exports in 2023 went to China, Syria, UAE and Venezuela. Other destinations (Malaysia, Singapore, Vietnam, "unknown") are assessed as ultimately China. | Confirmed (opened, full text) |
| https://www.eia.gov/international/content/analysis/countries_long/Iran/archive/pdf/iran_2021.pdf | Country Analysis Brief: Iran (2021) | US EIA | Jul 16, 2021 | "Iran sent nearly all of its crude oil and condensate exports to China and Syria in 2020." Also: oil relabelled as from Malaysia, Singapore, UAE, Iraq, Oman to hide Iranian origin. Covers the run-up to the development window (Jul 2021). | Confirmed |
| https://www.eia.gov/todayinenergy/detail.php?id=49116 | Iran's crude oil production fell to an almost 40-year low in 2020 | US EIA, Today in Energy | Aug 12, 2021 | Sanctions "limited its crude oil exports" (confirmed on page). I did not see the China statement in the text I read. | Confirmed (supporting only) |

The 2024 brief gives 2023 data. The 2021 brief covers 2020 only. I found no EIA page that states the 2021-2022 split directly (the 2024 brief says exports to China grew in 2022 and 2023). A 2022 version of the Iran brief was not found at the archive path (404).

## Gaps

- No page says in words "no gas pipeline between pair X and Y". All pipeline support is by complete listing and absence. This is a stated limitation.
- Iran LNG: only implicit support from EIA (gas is all by pipeline, no LNG in the text). No GIIGNL or IGU exporter list was obtained. No official page states "Iran has no liquefaction plant".
- Item 3 says "nearly all/almost 90%", not literally "no other buyer". The Iran 2024 brief gives the stronger form (the other named destinations are Syria, UAE, Venezuela, plus relabelled China-bound cargoes).
- No Iran brief for 2022 or 2023 was found. The Wayback Machine was offline, so no archive snapshots were checked.
- The EIA brief URLs with spaces need %20 encoding. Some paths from the web search (for example iran_2024.pdf, russia.pdf) return 404 when fetched directly.
- The 2025 China and Russia briefs exist but are out of date range and were excluded.
