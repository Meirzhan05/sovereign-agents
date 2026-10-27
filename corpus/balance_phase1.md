# Corpus balance (phase1-v2)

Built 2026-10-27T03:38:36+00:00 from code a1cd144f4c. Documents dated after 2024-12-31 are excluded. Counts are words after cleaning and deduplication (about 1.3 Olmo tokens per word, to be measured on the server).

Sources: ungdc_v14 (not downloaded), unsc_debates_v6 (built), kremlin_en_comai2024 (built), mid_en_comai2024 (built), cmfa_presscon_v6 (built), govinfo_cpd (not downloaded), miller_center_speeches (built)

## Per country

| Country | Documents | Words | Share | vs smallest | Words to drop to match smallest |
|---|---:|---:|---:|---:|---:|
| China | 36,702 | 6,181,040 | 12.7% | 16.1x | 5,796,590 |
| United States | 5,868 | 6,708,314 | 13.8% | 17.4x | 6,323,864 |
| Russia | 63,723 | 35,300,177 | 72.7% | 91.8x | 34,915,727 |
| Iran | 457 | 384,450 | 0.8% | 1.0x | 0 |

Largest / smallest country: 91.8x. Equal shares would be 25% each; capping every country at the smallest gives 1,537,800 words in total.

## Per source

| Country | Source | Documents | Words |
|---|---|---:|---:|
| China | cmfa_presscon_v6 | 32,549 | 4,434,438 |
| China | unsc_debates_v6 | 4,153 | 1,746,602 |
| United States | miller_center_speeches | 1,042 | 4,096,483 |
| United States | unsc_debates_v6 | 4,826 | 2,611,831 |
| Russia | kremlin_en_comai2024 | 33,143 | 16,735,421 |
| Russia | mid_en_comai2024 | 25,895 | 15,984,379 |
| Russia | unsc_debates_v6 | 4,685 | 2,580,377 |
| Iran | unsc_debates_v6 | 457 | 384,450 |

## Per translation status (words)

| Country | original_english | official_translation | unofficial_translation | machine_translation |
|---|---:|---:|---:|---:|
| China | 142,003 | 6,039,037 | 0 | 0 |
| United States | 6,699,925 | 8,389 | 0 | 0 |
| Russia | 175,812 | 33,158,018 | 1,966,347 | 0 |
| Iran | 380,510 | 3,940 | 0 | 0 |

## Per license class (words)

| Country | public_domain | open | share_alike | non_commercial |
|---|---:|---:|---:|---:|
| China | 1,746,602 | 0 | 4,434,438 | 0 |
| United States | 6,708,314 | 0 | 0 | 0 |
| Russia | 2,580,377 | 16,735,421 | 0 | 15,984,379 |
| Iran | 384,450 | 0 | 0 | 0 |

## Set-aside text (words, not in the counts above)

Turns by other speakers inside country documents, kept in `other_speakers` so a later decision can include or exclude them.

| Country | journalist_question | foreign_speaker | other_delegation |
|---|---:|---:|---:|
| China | 1,334,140 | 0 | 709 |
| United States | 0 | 0 | 3,272 |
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
| 2009 | 119,542 | 107,301 | 1,385,005 | 10,510 |
| 2010 | 118,105 | 111,103 | 1,312,662 | 9,531 |
| 2011 | 104,273 | 90,375 | 1,101,090 | 8,743 |
| 2012 | 87,264 | 93,893 | 1,409,899 | 12,985 |
| 2013 | 132,409 | 98,821 | 1,265,355 | 12,005 |
| 2014 | 171,896 | 121,882 | 1,670,750 | 19,061 |
| 2015 | 188,773 | 139,638 | 1,614,814 | 20,019 |
| 2016 | 254,718 | 158,271 | 2,076,018 | 20,911 |
| 2017 | 340,651 | 158,347 | 2,358,260 | 10,627 |
| 2018 | 363,467 | 200,902 | 2,424,393 | 20,573 |
| 2019 | 390,664 | 163,526 | 2,064,049 | 17,649 |
| 2020 | 562,859 | 248,570 | 1,950,954 | 20,370 |
| 2021 | 696,240 | 195,011 | 1,976,483 | 35,890 |
| 2022 | 612,583 | 214,369 | 2,335,530 | 30,656 |
| 2023 | 521,229 | 185,105 | 2,696,082 | 27,308 |
| 2024 | 314,609 | 20,200 | 0 | 0 |

## Topic tags (share of each country's words; documents can carry several tags)

| Topic | China | United States | Russia | Iran |
|---|---:|---:|---:|---:|
| agriculture_food | 2% | 27% | 14% | 1% |
| climate_environment | 4% | 13% | 22% | 3% |
| diplomacy | 52% | 64% | 69% | 51% |
| economy | 21% | 56% | 63% | 30% |
| energy | 3% | 25% | 35% | 12% |
| finance | 4% | 44% | 33% | 9% |
| human_rights | 16% | 43% | 41% | 63% |
| nuclear_nonproliferation | 4% | 8% | 15% | 21% |
| sanctions | 5% | 16% | 24% | 24% |
| security_military | 31% | 87% | 65% | 93% |
| technology | 3% | 10% | 27% | 6% |
| trade | 8% | 41% | 41% | 10% |
