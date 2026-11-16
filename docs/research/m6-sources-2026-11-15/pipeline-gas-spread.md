# Pipeline-gas transport half-spread τ from Comtrade (ADR 0042 Decision 2)

Computed November 15–16, 2026 by an AI agent. The Comtrade files were downloaded on the
Stetson server and are saved with their sidecars in
`<data>/raw/tradeflows/pipeline_spread/2026-11-16/` (with `manifest.json`).

## Result

**No positive τ is available. The cell stays provisional.** Only two partner-years
qualify, and in both China's CIF unit value is below the partner's FOB unit value.
The median CIF/FOB ratio is 0.7544, so half the margin is −0.1228. ADR 0042 assumes
a positive transport cost, so the build keeps the cell provisional with that value and
its reason, as `transport_spread` already does for a negative median (wheat).

| Partner-year | China CIF, US$/t | Partner FOB, US$/t | CIF/FOB |
|---|---|---|---|
| Kazakhstan 2015 | 188.46 | 273.03 | 0.6903 |
| Myanmar 2015 | 550.54 | 672.52 | 0.8186 |

Both ratios are data artefacts, not transport margins:

- **Kazakhstan 2015.** China's CIF value and Kazakhstan's FOB value are the same to the
  dollar (US$49,437,667). Only the weights differ (262,320 t against 181,069 t). One
  value was probably copied from the other, so the ratio measures a weight mismatch.
- **Myanmar 2015.** Myanmar's record covers 198,124 t; China's covers 2,884,710 t. The
  two records do not describe the same flow. Myanmar's annual record is flagged
  `isReported: false` and `isAggregate: true` by Comtrade.

## Why so few partner-years

Comtrade **estimated China's pipeline-gas net weights** in 2016 and 2018–2021 (flag
`isNetWgtEstimated`, legacy estimation flag 6). In each of those years China's unit
value is the same for every partner (for example 368.6 US$/t for Myanmar, Kazakhstan
and Uzbekistan in 2018, and 319.2 US$/t in 2019). So the weight was imputed from the
value at one standard unit value, and the CIF unit value is not the trade's own. The
same holds for China's monthly records (checked for June 2016, June 2019 and June 2021:
estimated weights, one unit value across partners). China's weights are reported, not
estimated, only in 2015 and 2017; in 2017 every partner's weight is estimated.

Turkmenistan, China's largest pipeline supplier, has no export record to China in any
year. Russia has none for 2020 or 2021 (Power of Siberia started in December 2019).
Uzbekistan reports a volume in cubic metres (alternative quantity) for 2019–2021, but
China's side has no measured quantity in those years, so no ratio can be formed.

Every refused candidate is listed in the cell's `excluded` field with its reason.

## Method

- **Pairs.** ADR 0042 Decision 2 says: "China's CIF import unit value from a partner
  divided by that partner's FOB export unit value to China". It does not limit the
  partner to the four simulated countries. For pipeline gas none of the four gives a
  pair (the by-origin table holds only the four, and Russia files no export record), so
  the build uses China's five pipeline suppliers: Kazakhstan (M49 398), Uzbekistan
  (860), Turkmenistan (795), Myanmar (104) and Russia (643). This extends the pair set
  beyond the four countries for this series only; the other series still use the
  four-country by-origin table.
- **Data.** Comtrade public preview, annual (`C/A/HS`), HS 271121 (natural gas, gaseous
  state), 2015–2021, before May 2022 (TM1) and 2025 (TM6). Annual records are used
  because most of these partners do not report monthly. Per year, two requests:
  - China's imports: `https://comtradeapi.un.org/public/v1/preview/C/A/HS?period=<year>&reporterCode=156&partnerCode=398,860,795,104,643&cmdCode=271121&flowCode=M&includeDesc=true`
  - Partners' exports: `https://comtradeapi.un.org/public/v1/preview/C/A/HS?period=<year>&reporterCode=398,860,795,104,643&partnerCode=156&cmdCode=271121&flowCode=X&includeDesc=true`
- **A partner-year qualifies** when both country-total records exist (customs C00, all
  transport modes, no second partner), China's has a CIF value and the partner's a FOB
  value, and neither net weight is flagged as estimated by Comtrade.
- **τ** = (median CIF/FOB ratio − 1) / 2. A negative τ is kept as a provisional value.

## Code and commands

- `tradeflows/pipeline_spread.py`: download (`--download`) and the partner-year pairing.
- `tradeflows/world_inputs.py`: `Sources.pipeline_spread` (default: the latest folder,
  `--pipeline-spread` to choose one); `transport_spread` uses it for pipeline gas. The
  files read are hashed into the world-inputs manifest; the cell lists the partner-years,
  their unit values and the excluded candidates.

```bash
uv run python -m tradeflows.pipeline_spread --download
```

## What could replace it

A positive τ needs a measured China-side quantity. Options, none built: China Customs'
own monthly releases (quantity in kg and value by origin) against the partners' national
statistics; or the engineering estimate in `band-delta.md` item 3 (about 2% per
1,000 km, provisional). This is an owner decision.

## Owner decision, November 16, 2026: the engineering estimate

The owner chose the engineering estimate (option 1 of the discussion on November 16). When
the trade data gives no positive τ, the build now uses τ = 2% per 1,000 km × 1,833 km =
**0.03666**, labeled `estimated`. This is a recorded deviation from ADR 0042 Decision 2's
CIF/FOB rule.

- **Rate:** Kaufmann and Feizlmayr (ILF Consulting), Oil & Gas Journal, March 8, 2004:
  $1.43/MMBtu over 6,300 km, about 4% of a $5.75/MMBtu border price per 1,000 km, so a 2%
  half-margin per 1,000 km (`band-delta.md`, item 3).
- **Distance:** 1,833 km, the Central Asia–China pipeline from the Turkmen–Uzbek border to
  Khorgos. Secondary sources (Global Energy Monitor and others); no primary CNPC page was found.
- **Limit:** Russia's pipeline gas is priced at the Chinese border, so for that route this
  is an upper reading.
- The Comtrade result (−0.12275) is kept in the cell as `trade_data_check`.
- A search on November 16 for a pre-2022 source with both prices found none (Caspian
  Barrel, Trend/Xinhua, Jamestown, OIES NG 155, S&P Global Platts were checked).
