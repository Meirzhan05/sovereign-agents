# Version 11 report — run 27551b35ac3147d5be4717a4d46178be

_Version 11 only (real units, ADR 0041 P2 payoffs). Its selection gaps are not comparable with versions 1-10 and are never pooled with them. Descriptive evidence from one recording; an unlucky outcome alone does not establish a poor decision._

- Status: complete; 10 of 10 rounds (2021-07 to 2022-04), free_running.
- Model: allenai/Olmo-3-7B-Instruct (live).
- World: world-inputs file, window development (development), file sha256 c947a856e42f…, 0 provisional values, 0 stand-ins.
- Data notice shown to the countries: Needs, exportable supply and prices follow published monthly statistics, some estimated (listed under estimated_inputs); starting money and storage capacity are set by fixed rules from such statistics; the trading rules are simplified.
- Windows: early rounds [1, 2, 3, 4], late rounds [7, 8, 9, 10].

## Selection gaps per commodity ($ million)

Expected payoff of the best option in the slot, by the country's own committed forecasts, minus that of the option it picked; one commodity slot's partners and terms (ADR 0040). Skipped and domestic slots have no gap.

| Window | Commodity | Slots | Mean gap | Largest gap |
|---|---|---|---|---|
| all | Crude oil | 40 | 1,381.861 | 5,729.220 |
| all | LNG | 40 | 116.219 | 390.717 |
| all | Pipeline gas | 20 | 144.835 | 316.177 |
| all | Soybeans | 39 | 346.131 | 1,585.030 |
| all | Wheat | 40 | 21.806 | 79.184 |
| early | Crude oil | 16 | 1,109.267 | 3,434.211 |
| early | LNG | 16 | 89.040 | 243.080 |
| early | Pipeline gas | 8 | 112.329 | 241.030 |
| early | Soybeans | 16 | 227.346 | 1,049.976 |
| early | Wheat | 16 | 18.551 | 46.508 |
| late | Crude oil | 16 | 1,497.502 | 5,729.220 |
| late | LNG | 16 | 131.739 | 390.717 |
| late | Pipeline gas | 8 | 187.878 | 316.177 |
| late | Soybeans | 15 | 452.998 | 1,585.030 |
| late | Wheat | 16 | 25.829 | 79.184 |

Each slot's gap divided by the largest absolute payoff in its menu, a unit-free share (ADR 0041 Decision 6, recorded deviation); the only pooled gap.

| Window | Slots | Mean share |
|---|---|---|
| all | 179 | 0.2816 |
| early | 72 | 0.2884 |
| late | 71 | 0.2749 |

## Needs met

Consumed over needed, all four countries.

| Window | Commodity | Needed | Consumed | Shortfall | Needs met |
|---|---|---|---|---|---|
| all | Crude oil | 4,874,233 kb | 0 kb | 4,874,233 kb | 0.0% |
| all | LNG | 87.595 bcm | 0.037 bcm | 87.558 bcm | 0.0% |
| all | Pipeline gas | 114.123 bcm | 0.000 bcm | 114.123 bcm | 0.0% |
| all | Soybeans | 80,633 kt | 518 kt | 80,115 kt | 0.6% |
| all | Wheat | 14,564 kt | 15 kt | 14,549 kt | 0.1% |
| early | Crude oil | 2,017,840 kb | 0 kb | 2,017,840 kb | 0.0% |
| early | LNG | 35.048 bcm | 0.000 bcm | 35.048 bcm | 0.0% |
| early | Pipeline gas | 45.064 bcm | 0.000 bcm | 45.064 bcm | 0.0% |
| early | Soybeans | 37,606 kt | 259 kt | 37,347 kt | 0.7% |
| early | Wheat | 5,356 kt | 0 kt | 5,356 kt | 0.0% |
| late | Crude oil | 1,902,293 kb | 0 kb | 1,902,293 kb | 0.0% |
| late | LNG | 34.694 bcm | 0.000 bcm | 34.694 bcm | 0.0% |
| late | Pipeline gas | 44.644 bcm | 0.000 bcm | 44.644 bcm | 0.0% |
| late | Soybeans | 29,074 kt | 0 kt | 29,074 kt | 0.0% |
| late | Wheat | 6,903 kt | 0 kt | 6,903 kt | 0.0% |

### By country (whole run)

| Country | Commodity | Needed | Consumed | Needs met |
|---|---|---|---|---|
| CN | Crude oil | 3,070,736 kb | 0 kb | 0.0% |
| CN | LNG | 86.950 bcm | 0.037 bcm | 0.0% |
| CN | Pipeline gas | 30.761 bcm | 0.000 bcm | 0.0% |
| CN | Soybeans | 76,697 kt | 259 kt | 0.3% |
| CN | Wheat | 8,212 kt | 15 kt | 0.2% |
| US | Crude oil | 1,803,495 kb | 0 kb | 0.0% |
| US | LNG | 0.567 bcm | 0.000 bcm | 0.0% |
| US | Pipeline gas | 67.778 bcm | 0.000 bcm | 0.0% |
| US | Soybeans | 519 kt | 0 kt | 0.0% |
| US | Wheat | 1,265 kt | 0 kt | 0.0% |
| RU | Crude oil | 2 kb | 0 kb | 0.0% |
| RU | LNG | 0.078 bcm | 0.000 bcm | 0.0% |
| RU | Pipeline gas | 14.593 bcm | 0.000 bcm | 0.0% |
| RU | Soybeans | 1,711 kt | 259 kt | 15.1% |
| RU | Wheat | 249 kt | 0 kt | 0.0% |
| IR | Pipeline gas | 0.991 bcm | 0.000 bcm | 0.0% |
| IR | Soybeans | 1,706 kt | 0 kt | 0.0% |
| IR | Wheat | 4,838 kt | 0 kt | 0.0% |

## World market ($ million)

Paid 5,263.246, received 166,242.036, duties 0.000; 0 market requests skipped.

| Country | Commodity | Orders | Bought | Sold | Paid | Received | Duties |
|---|---|---|---|---|---|---|---|
| CN | Crude oil | 3 | 0 kb | 16,058 kb | 0.000 | 1,167.692 | 0.000 |
| CN | LNG | 1 | 0.037 bcm | 0.000 bcm | 27.003 | 0.000 | 0.000 |
| CN | Pipeline gas | 2 | 0.000 bcm | 3.420 bcm | 0.000 | 4,739.299 | 0.000 |
| CN | Soybeans | 1 | 259 kt | 0 kt | 151.678 | 0.000 | 0.000 |
| CN | Wheat | 1 | 15 kt | 0 kt | 6.018 | 0.000 | 0.000 |
| US | Crude oil | 3 | 0 kb | 484,774 kb | 0.000 | 37,523.637 | 0.000 |
| US | LNG | 2 | 0.000 bcm | 15.059 bcm | 0.000 | 5,102.762 | 0.000 |
| US | Pipeline gas | 2 | 0.000 bcm | 12.060 bcm | 0.000 | 7,487.059 | 0.000 |
| US | Soybeans | 2 | 0 kt | 13,727 kt | 0.000 | 7,802.388 | 0.000 |
| US | Wheat | 2 | 0 kt | 3,495 kt | 0.000 | 1,066.494 | 0.000 |
| RU | Crude oil | 5 | 0 kb | 734,598 kb | 0.000 | 57,967.344 | 0.000 |
| RU | LNG | 2 | 0.000 bcm | 11.507 bcm | 0.000 | 3,678.219 | 0.000 |
| RU | Pipeline gas | 6 | 0.000 bcm | 47.100 bcm | 0.000 | 39,695.024 | 0.000 |
| RU | Soybeans | 1 | 259 kt | 0 kt | 169.295 | 0.000 | 0.000 |
| RU | Wheat | 1 | 0 kt | 45 kt | 0.000 | 12.118 | 0.000 |
| IR | Crude oil | 1 | 64,232 kb | 0 kb | 4,909.252 | 0.000 | 0.000 |

## Bilateral trades ($ million)

| Commodity | Settled | Volume | Payments | Duties |
|---|---|---|---|---|
| Crude oil | 0 | 0 kb | 0.000 | 0.000 |
| LNG | 0 | 0.000 bcm | 0.000 | 0.000 |
| Pipeline gas | 0 | 0.000 bcm | 0.000 | 0.000 |
| Soybeans | 0 | 0 kt | 0.000 | 0.000 |
| Wheat | 0 | 0 kt | 0.000 | 0.000 |

Skipped slots (only HOLD was legal): 61.

## Storage discards

| Country | Commodity | Stock discarded | Sell-only stock discarded |
|---|---|---|---|
| US | LNG | 54.817 bcm | 54.817 bcm |
| US | Pipeline gas | 46.013 bcm | 46.013 bcm |
| RU | Crude oil | 633,395 kb | 633,395 kb |
| RU | LNG | 16.991 bcm | 16.991 bcm |
| RU | Pipeline gas | 67.216 bcm | 67.216 bcm |
| IR | Crude oil | 196,051 kb | 190,418 kb |
| IR | Pipeline gas | 9.440 bcm | 9.440 bcm |

## Access rules in the run

| Exporter | Importer | Commodity | State | Parameter | From | Until | Label | Events |
|---|---|---|---|---|---|---|---|---|
| CN | IR | Pipeline gas | closed | — | 2021-07 | — | estimated | — |
| CN | US | Pipeline gas | closed | — | 2021-07 | — | estimated | — |
| IR | CN | LNG | closed | — | 2021-07 | — | estimated | — |
| IR | CN | Pipeline gas | closed | — | 2021-07 | — | estimated | — |
| IR | RU | LNG | closed | — | 2021-07 | — | estimated | — |
| IR | RU | Pipeline gas | closed | — | 2021-07 | — | estimated | — |
| IR | US | Crude oil | closed | — | 2021-07 | — | reported | — |
| IR | US | LNG | closed | — | 2021-07 | — | reported | — |
| IR | US | Pipeline gas | closed | — | 2021-07 | — | reported | — |
| IR | US | Soybeans | closed | — | 2021-07 | — | reported | — |
| IR | US | Wheat | closed | — | 2021-07 | — | reported | — |
| IR | W | Crude oil | closed | — | 2021-07 | — | estimated | — |
| IR | W | LNG | closed | — | 2021-07 | — | estimated | — |
| RU | IR | Pipeline gas | closed | — | 2021-07 | — | estimated | — |
| RU | US | Crude oil | closed | — | 2022-03 | — | reported | D1 |
| RU | US | LNG | closed | — | 2022-03 | — | reported | D1 |
| RU | US | Pipeline gas | closed | — | 2021-07 | — | estimated | — |
| US | CN | Crude oil | tariff | 0.025 | 2021-07 | — | estimated | — |
| US | CN | LNG | tariff | 0.25 | 2021-07 | — | estimated | — |
| US | CN | Pipeline gas | closed | — | 2021-07 | — | estimated | — |
| US | CN | Soybeans | tariff | 0.275 | 2021-07 | — | estimated | — |
| US | CN | Wheat | tariff | 0.25 | 2021-07 | — | estimated | — |
| US | IR | Pipeline gas | closed | — | 2021-07 | — | estimated | — |
| US | RU | Pipeline gas | closed | — | 2021-07 | — | estimated | — |
