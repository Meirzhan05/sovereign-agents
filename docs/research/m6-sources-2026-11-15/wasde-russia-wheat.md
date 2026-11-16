# WASDE editions for Russia's wheat (ADR 0043 Decision 4)

Transcribed November 15, 2026. Rule (owner, November 15, 2026): a round uses the latest
edition published before the first day of the round's month. The code is
`tradeflows/wasde.py` (data) and `wasde_vintage` in `tradeflows/world_inputs.py` (step).

## What the step does

Russia's 2022 wheat cells in the four-commodity table come from a USDA PSD download of
October 2026 (method `psd_spread`, provisional: a later vintage than the rule allows).
For each such cell, for the round month t, the step takes the WASDE edition published before
t and Russia's marketing-year total in it (July to June; exports for `sell`, imports for
`need`). It subtracts the months of that marketing year the table already holds from
monthly data (up to the cell's source month, as `commodities/resolve.py` step 7 does) and
spreads the rest evenly over the remaining months. The cell becomes `estimated`. The table's
own value is kept as `table_value`.

Guard: the table's note says how many months were already resolved ("minus the N months
already resolved, spread evenly over M months"). If N differs from the number of months the
step can see and subtract, the cell stays provisional and its reason says so. Russia's
soybeans are not in WASDE and this step does not touch them.

## Editions (all files read in full header; HTTP 200)

Base: https://esmis.nal.usda.gov/sites/default/release-files/3t945q76s/
Release dates are from the ESMIS listing (esmis.nal.usda.gov/publication/world-agricultural-supply-and-demand-estimates, pages 5 and 6). The text files print only the month in their page headers.
The Jun and Jul 2021 files are named `latest.txt`.

| Edition | Released | Path after base | sha256 of the .txt |
|---|---|---|---|
| WASDE-613 | 2021-06-10 | kh04fk547/3197zh727/latest.txt | c55cb511ab168cbd0c6d92af7c476c22923c604afa21bedf69edfade41d493fb |
| WASDE-614 | 2021-07-12 | b2774s581/hx11zc10z/latest.txt | a9bfcc61110e1bd25b2c52ee52810dd188c370534f0430bb2c5427be93dba6db |
| WASDE-615 | 2021-08-12 | 9019t127d/v405t727t/wasde0821.txt | 0cb07133b4e91959f65c799d1e921665ce5b7c1cce0dd412aae8e04b4d05ae3f |
| WASDE-616 | 2021-09-10 | gf06h129z/c247fr540/wasde0921.txt | 8d99c22992859c58ad2cfe3e4b6a8ca1828d31ed5df2c75d0805af48cbe025c4 |
| WASDE-617 | 2021-10-12 | cc08jf37b/6d570x89h/wasde1021.txt | fcd738be0b2113605992e6f39ceb06654a93ad450795e5905b937cb48e51d0f7 |
| WASDE-618 | 2021-11-09 | wp989j89k/t148gj30v/wasde1121.txt | 767061653c246eb45b4298f276415fde5430b2640090edfb2077a2ff7c8a0b5a |
| WASDE-619 | 2021-12-09 | m039m632s/td96m352w/wasde1221.txt | 7a4778d1c46b65a03b0bc94ef6ea3cb5c0e56a41db0060f60dcc16e6d9e959cd |
| WASDE-620 | 2022-01-12 | pv63h1937/s1785p515/wasde0122.txt | cdb453605da70091309c8b520dd395e7ccb19fdcfa9aca1b40991c997f3d705b |
| WASDE-621 | 2022-02-09 | w0893f10d/2514pn640/wasde0222.txt | 903f01c0866b177c6ae0a953e5b39476a310c4082fce39a6cedc4995187e8258 |
| WASDE-622 | 2022-03-09 | fj237573x/4b29c983s/wasde0322.txt | eb895950bdea3769f88424ee2d580cd8cffe4641cb2e877c72cb6b5fb615bd5a |
| WASDE-623 | 2022-04-08 | jw828h37k/qn59r7817/wasde0422.txt | ce14ad69ea976f0145a31dfa599d3581a7658e69538353963c97e8153b842c4a |

The December 2021 edition was released on December 9, not December 10 (the ESMIS listing
says Dec 09 2021).

## Russia, World Wheat Supply and Use (million metric tons)

Table "World Wheat Supply and Use" (page 18 of each file: 2020/21 Est.; page 19, "(Contd.)":
2021/22 Proj., where the edition's own month is the last month row). Columns: imports are the
third figure and exports the sixth figure of the row.

| Edition (released) | 2021/22 Proj. exports | 2021/22 Proj. imports | 2020/21 Est. exports | 2020/21 Est. imports | Row used (2021/22) |
|---|---|---|---|---|---|
| 613 (2021-06-10) | 40.00 | 0.50 | 38.50 | 0.45 | Jun |
| 614 (2021-07-12) | 40.00 | 0.50 | 38.50 | 0.45 | Jul |
| 615 (2021-08-12) | 35.00 | 0.50 | 38.50 | 0.40 | Aug |
| 616 (2021-09-10) | 35.00 | 0.50 | 38.50 | 0.40 | Sep |
| 617 (2021-10-12) | 35.00 | 0.50 | 38.50 | 0.40 | Oct |
| 618 (2021-11-09) | 36.00 | 0.50 | 38.50 | 0.40 | Nov |
| 619 (2021-12-09) | 36.00 | 0.50 | 38.50 | 0.40 | Dec |
| 620 (2022-01-12) | 35.00 | 0.50 | 39.10 | 0.40 | Jan |
| 621 (2022-02-09) | 35.00 | 0.50 | 39.10 | 0.40 | Feb |
| 622 (2022-03-09) | 32.00 | 0.30 | 39.10 | 0.40 | Mar |
| 623 (2022-04-08) | 33.00 | 0.30 | 39.10 | 0.40 | Apr |

Rounds that use them (development window, source month t-1): round 2022-02 uses 620,
2022-03 uses 621, 2022-04 uses 622. The 2022-01 round uses 619 (Dec 9).

## Not covered

Russia's soybeans and Iran's wheat and soybeans are not in any WASDE edition (see
`storage.md`, section C).
