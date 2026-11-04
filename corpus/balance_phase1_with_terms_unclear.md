# Corpus balance (phase1-v4)

Built 2026-11-03T05:55:00+00:00 from code 277e5a1a00 with uncommitted changes (terms_unclear included by request: no clear license, not for release). Documents dated after 2024-12-31 are excluded. Counts are words after cleaning and deduplication (about 1.3 Olmo tokens per word, to be measured on the server).

Sources: ungdc_v14 (not downloaded), unsc_debates_v6 (built), kremlin_en_comai2024 (built), mid_en_comai2024 (built), cmfa_presscon_v6 (built), govinfo_cpd (built), miller_center_speeches (built), tehran_times (built), mehr_news_en (built)

## Per country

| Country | Documents | Words | Share | vs smallest | Words to drop to match smallest |
|---|---:|---:|---:|---:|---:|
| China | 36,702 | 6,181,040 | 8.1% | 1.0x | 0 |
| United States | 21,485 | 28,355,622 | 37.0% | 4.6x | 22,174,582 |
| Russia | 63,723 | 35,300,177 | 46.0% | 5.7x | 29,119,137 |
| Iran | 22,787 | 6,876,747 | 9.0% | 1.1x | 695,707 |

Largest / smallest country: 5.7x. Equal shares would be 25% each; capping every country at the smallest gives 24,724,160 words in total.

## Per source

| Country | Source | Documents | Words |
|---|---|---:|---:|
| China | cmfa_presscon_v6 | 32,549 | 4,434,438 |
| China | unsc_debates_v6 | 4,153 | 1,746,602 |
| United States | govinfo_cpd | 15,679 | 21,887,514 |
| United States | miller_center_speeches | 980 | 3,856,277 |
| United States | unsc_debates_v6 | 4,826 | 2,611,831 |
| Russia | kremlin_en_comai2024 | 33,143 | 16,735,421 |
| Russia | mid_en_comai2024 | 25,895 | 15,984,379 |
| Russia | unsc_debates_v6 | 4,685 | 2,580,377 |
| Iran | tehran_times | 10,442 | 3,514,561 |
| Iran | mehr_news_en | 11,888 | 2,977,736 |
| Iran | unsc_debates_v6 | 457 | 384,450 |

## Per translation status (words)

| Country | original_english | official_translation | unofficial_translation | machine_translation | unknown_origin |
|---|---:|---:|---:|---:|---:|
| China | 142,003 | 6,039,037 | 0 | 0 | 0 |
| United States | 28,347,233 | 8,389 | 0 | 0 | 0 |
| Russia | 175,812 | 33,158,018 | 1,966,347 | 0 | 0 |
| Iran | 3,895,071 | 3,940 | 0 | 0 | 2,977,736 |

## Per license class (words)

| Country | public_domain | open | share_alike | non_commercial | terms_unclear |
|---|---:|---:|---:|---:|---:|
| China | 1,746,602 | 0 | 4,434,438 | 0 | 0 |
| United States | 28,355,622 | 0 | 0 | 0 | 0 |
| Russia | 2,580,377 | 16,735,421 | 0 | 15,984,379 | 0 |
| Iran | 384,450 | 0 | 0 | 0 | 6,492,297 |

## Set-aside text (words, not in the counts above)

Turns by other speakers inside country documents, kept in `other_speakers` so a later decision can include or exclude them.

| Country | journalist_question | foreign_speaker | other_delegation |
|---|---:|---:|---:|
| China | 1,334,140 | 0 | 709 |
| United States | 652,378 | 696,076 | 3,272 |
| Russia | 1,293,851 | 310,389 | 0 |
| Iran | 0 | 0 | 0 |

## Per year (words)

| Year | China | United States | Russia | Iran |
|---|---:|---:|---:|---:|
| before 1990 | 0 | 3,238,962 | 0 | 0 |
| 1990 | 0 | 14,033 | 0 | 0 |
| 1991 | 0 | 20,870 | 0 | 0 |
| 1992 | 15,620 | 58,150 | 14,689 | 4,475 |
| 1993 | 19,332 | 68,378 | 30,756 | 2,354 |
| 1994 | 17,389 | 57,626 | 32,431 | 6,898 |
| 1995 | 27,217 | 60,659 | 37,593 | 2,471 |
| 1996 | 23,109 | 72,761 | 24,971 | 4,685 |
| 1997 | 16,025 | 32,311 | 20,797 | 1,948 |
| 1998 | 17,332 | 41,871 | 28,997 | 5,641 |
| 1999 | 27,112 | 49,767 | 34,301 | 2,638 |
| 2000 | 44,932 | 118,344 | 435,841 | 2,318 |
| 2001 | 41,739 | 69,167 | 410,898 | 6,561 |
| 2002 | 49,590 | 59,926 | 357,440 | 13,724 |
| 2003 | 131,379 | 96,673 | 1,060,732 | 6,923 |
| 2004 | 156,169 | 79,303 | 864,118 | 3,066 |
| 2005 | 167,124 | 46,070 | 978,580 | 2,177 |
| 2006 | 163,662 | 61,645 | 1,106,731 | 19,446 |
| 2007 | 134,895 | 61,312 | 970,357 | 9,318 |
| 2008 | 149,132 | 93,172 | 1,249,601 | 12,969 |
| 2009 | 119,542 | 1,492,121 | 1,385,005 | 10,510 |
| 2010 | 118,105 | 1,637,929 | 1,312,662 | 9,531 |
| 2011 | 104,273 | 1,306,318 | 1,101,090 | 8,743 |
| 2012 | 87,264 | 1,622,773 | 1,409,899 | 12,985 |
| 2013 | 132,409 | 1,150,890 | 1,265,355 | 12,005 |
| 2014 | 171,896 | 1,331,559 | 1,670,750 | 19,061 |
| 2015 | 188,773 | 1,362,256 | 1,614,814 | 329,068 |
| 2016 | 254,718 | 1,444,599 | 2,076,018 | 586,765 |
| 2017 | 340,651 | 1,261,302 | 2,358,260 | 620,184 |
| 2018 | 363,467 | 1,521,643 | 2,424,393 | 576,298 |
| 2019 | 390,664 | 1,716,798 | 2,064,049 | 677,139 |
| 2020 | 562,859 | 2,261,174 | 1,950,954 | 750,557 |
| 2021 | 696,240 | 1,513,143 | 1,976,483 | 841,262 |
| 2022 | 612,583 | 1,606,930 | 2,335,530 | 797,371 |
| 2023 | 521,229 | 1,542,039 | 2,696,082 | 774,169 |
| 2024 | 314,609 | 1,183,148 | 0 | 743,487 |

## Topic tags (share of each country's words; documents can carry several tags)

| Topic | China | United States | Russia | Iran |
|---|---:|---:|---:|---:|
| agriculture_food | 2% | 18% | 14% | 5% |
| climate_environment | 4% | 27% | 22% | 2% |
| diplomacy | 52% | 45% | 69% | 43% |
| economy | 21% | 69% | 63% | 37% |
| energy | 3% | 37% | 35% | 26% |
| finance | 4% | 40% | 33% | 13% |
| human_rights | 16% | 31% | 41% | 11% |
| nuclear_nonproliferation | 4% | 8% | 15% | 13% |
| sanctions | 5% | 10% | 24% | 19% |
| security_military | 31% | 68% | 65% | 33% |
| technology | 3% | 30% | 27% | 4% |
| trade | 8% | 36% | 41% | 26% |
