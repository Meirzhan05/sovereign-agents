# Primary comparator for C1, frozen at stage 1 — November 5, 2026

Holdout plan Section 7, BA1 and BA2; ADR 0038 item 3; ADR 0039 item 1. Code:
`tradeflows/comparator.py` (rules in its docstring), tests
`tradeflows/tests/test_comparator.py`. Every number below is in
`2026-11-05-primary-comparator.json`, with each raw file's sha256.

## Choice

**No change, `S_b(t) = R(t−1)`, for all five of China's series.** It had the lowest
one-step mean absolute share error on the development window (January 2019 – April
2022) in every series. No series was decided by a tie.

| Series | Sources | No change | Trend | Seasonal | Months scored | Choice |
|---|---|---|---|---|---|---|
| Crude (2709) | Russia, US, other origins (Iran included) | **1.535** | 1.611 | — | 28 | no change |
| LNG (271111) | Russia, US, Iran, W | **1.940** | 2.189 | — | 40 | no change |
| Pipeline gas (271121) | Russia, US, Iran, W | **0.475** | 1.261 | — | 36 | no change |
| Soybeans (1201) | Russia, US, Iran, W | **5.797** | 14.505 | 7.884 | 40 | no change |
| Wheat (1001) | Russia, US, Iran, W | **4.126** | 5.387 | 6.709 | 40 | no change |

Errors are in percentage points: per month, the mean over sources of
`|forecast share − real share|`, then the mean over the scored months. C1 therefore
compares the country adapters with no change on every series. The other baselines stay
secondary (ADR 0038 item 3). The comparator's test-month values will come from the
scoring vintage at stage 3 (TM2), not from this download.

## Data

- **Source.** UN Comtrade's keyless `preview` endpoint. Reporter China (156),
  imports (M), from the World (0), Russia (643), the US (842) and Iran (364), for the five
  HS codes. One call per month, October 2017 – April 2022 (55 files), plus Comtrade's
  `partnerAreas.json`, which confirms the partner codes. No key was needed and no request
  was refused.
- **Saved.** `~/sovereign-agents-data/raw/tradeflows/chn_imports_by_origin_201710_202204/2026-11-05/`,
  outside git as the `tradeflows/` convention requires. Each file has a `.source.json`
  sidecar (URL, publisher page, retrieval time, sha256, bytes). `manifest.json` was
  written last; its sha256 is
  `6338e30c1e8f1c6035a3e9d634c724949ad80f673aaadbb29413cbcb291eaee0`. The files were
  retrieved 2026-11-06 03:03–03:10 UTC, the evening of November 5 locally. The folder
  name was given as `--snapshot 2026-11-05`; the command's default would have been the
  UTC date, 2026-11-06.
- **No later month.** The URL builder and the reader refuse any month after April 2022,
  and tests check it. No 2025–2026 by-origin data was requested (TM6). The getDA
  availability listing, which covers later months, was not downloaded. A month counts
  as filed when its file has records.
- **Recomputing.** Run `uv run python -m tradeflows.comparator choose`. It re-reads the
  snapshot named in the `.json` record (not the latest folder), checks every file and
  the manifest against their sha256 and refuses unlisted files. It exits with an error
  if the recomputed choice differs from `FROZEN_COMPARATOR` or if any recorded number
  differs, so a new vintage with the same choice still fails. `--write` rewrites the
  record only after those checks pass, and only from the recorded snapshot.

## Rules applied, and the cases they met

- **Shares from net weight (kg), some of it estimated from value.** Units cancel within
  a series, so the tonne-to-barrel and tonne-to-cubic-metre factors (stage 2) do not
  affect shares. But Comtrade fills some weights itself, as the value divided by one
  unit value (`isNetWgtEstimated`, `legacyEstimationFlag` 6). Where it does, the share
  is in effect a share of dollar value, not of volume (next bullet).
- **Crude uses three sources (ADR 0039):** other origins = China's total − Russia − US,
  with Iran included. The other four series use four sources (1.1b, 1.7): `W` = China's
  total − Russia − US − Iran. A partner absent from a filed month's file is a zero,
  since Comtrade stores no zero rows.
- **Candidates.** No change and trend for crude, LNG and pipeline gas. No change, trend
  and seasonal for soybeans and wheat (1.6, BA1). Trend is cut at zero, and a zero
  seasonal denominator gives no change (BA2). Each forecast is made per source flow,
  and its shares are the flows over their sum.
- **Months missing in Comtrade (BA1: candidates compared on the months all of them
  have).** China's World crude record for April, May and December 2018 gives a value
  but no weight. Its partner records each include one shipment with no weight: Albania
  ($461 and $908) and Ethiopia ($131). Those three link-months are missing. That
  removes every 2019 crude month from the comparison: no change for January 2019
  needs December 2018, and each 2019 trend window contains one of the three months.
  Crude is scored on January 2020 – April 2022 (28 months). December 2018 LNG gives its
  weight only in `altQty` (unit kg), and that weight is used.
- **Combined January–February values (TM2, check 3, applied to this download).**
  When China's World record of a series has equal weight and equal value in January and
  February, that year's pair is one combined figure split evenly; every record of the
  series with an equal pair that year is treated so. That happens for pipeline gas: the
  World record in 2018, 2019 and 2020, and Russia in 2020. A partner with an equal pair
  while the World record is not combined would be reported as a note and left as
  published; none occurred. For forecast inputs, the pair's total is split by the
  number of days. January and February 2019 and 2020 are not scored for
  pipeline gas (36 months). No other series has a combined pair.
- **Comtrade's estimated weights.** 85 of 85 pipeline-gas records carry Comtrade's
  estimated-weight flag, as do 12 of 196 crude records, 9 of 142 LNG, 10 of 164 soybean
  and 15 of 137 wheat. They are used as published.
  - **Pipeline gas is a value series.** Every weight is the value over one unit value
    per month: Russia's unit value equals the World's in all 28 months that have both
    (largest relative difference 2.5 × 10⁻¹²), and a partner's weight share differs
    from its value share by at most 5.5 × 10⁻¹³. Its shares, and its 0.475 / 1.261
    errors, are dollar-value shares.
  - **The other series, less so.** Every crude, LNG, soybean and wheat record of
    October–December 2017 is estimated. For crude, LNG and soybeans each month uses
    one unit value for all partners, so those months' shares are value shares too;
    wheat's partner unit values differ from the World's. These months are inputs
    only, never scored. Elsewhere only China's World total is estimated while the
    partner weights are reported: LNG 2018-09, soybeans 2022-04, wheat 2018-12, 2019-02, 2021-02 and
    2021-10. Wheat 2018-09 has both the US and the World estimated. A residual
    (`W`, other origins) in such a month mixes an estimated total with reported
    partner weights.
  - **For stage 3.** China's bulletin gives volumes. TM2 check 4 compares Comtrade
    with the bulletin; for pipeline gas, and in the months above, part of any
    difference is the change from value-based to volume-based figures, not a
    revision, and the report must say so.
  - The choice is unaffected: these are the series as Comtrade publishes them, the
    same for every candidate.
- **Shared Comtrade rules.** The country-total filter, the weight pick (`netWgt`, else
  `qty` or `altQty` in kg) and the value pick (CIF first for imports) are the ones in
  `tradeflows/sources.py`, shared with the trade-table HS 2709 reader. China's
  `primaryValue` equals its CIF value in all 724 total records here, and no record of
  the trade-table 2024 snapshot has its weight only in `altQty`, so sharing changed
  neither output.
- **Empty and filtered months.** A month file with no rows is Comtrade's unfiled month.
  A file with rows for a series but no country-total row among them is refused rather
  than read as unfiled; none occurred.
- **Ties.** A difference under 10⁻⁹ pp counts as a tie and goes to no change. None
  occurred. Two details go beyond BA1's text, which says only "ties go to no change"
  (recorded as deviations in plan BA1): the 10⁻⁹ pp tolerance, and a tie between trend
  and seasonal going to trend (the earlier candidate). Neither applied.

## Sensitivities (not used for the choice)

- **Pipeline gas, combined months scored on Comtrade's even split:** no change 0.500,
  trend 1.250 (40 months). The choice is unchanged.
- **Crude with 2019 included.** For April, May and December 2018, China's World weight
  was replaced by the sum of its partner records, with the one weightless shipment
  counted as zero. Four extra Comtrade files (2709, all partners, 2018-03, 04, 05, 12)
  are saved with sidecars and a `manifest.json` (written last; sha256
  `8b7d008bc2b8e159af41d9c3459bb7f3fd02c7e0e38ba8955bd8fb67511af704`) under
  `~/sovereign-agents-data/raw/tradeflows/chn_crude_all_partners_2018_sensitivity/2026-11-05/`.
  In every one of the four months the partner values sum exactly to China's World
  value, and in March 2018, where China's World weight exists, the partner weights
  sum to it exactly (39,165,884,309 kg); the code refuses a file where either fails.
  Result: no change 1.402, trend 1.569 (40 months); 2019 alone: 1.092 and 1.470 (12
  months). The choice is unchanged.
  - It was first computed with a scratch script. It is now reproduced by the committed
    module (`crude_sensitivity`, run by `choose`; the files were downloaded
    2026-11-06 03:12 UTC, the manifest written afterwards from the same files), and
    the `.json` record holds it under `sensitivity_crude_world_from_partner_sum`
    with its own file hashes. It does not enter the choice.

## What this is not

This is a stage-1 design choice made on development months. It is not a score of the
test window or of any model. No simulation, model or 2025–2026 by-origin value was used.
