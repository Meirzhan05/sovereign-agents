# Unit conversion factors: source record

**Date:** November 9, 2026. **Record version:** `conversion-factors-1`.
**Status: Accepted (TM6 stage 2), by the owner on November 10, 2026.** The owner took
every recommended choice (see "Owner choices"): F1 one world factor, 7.32; F2 CER's
1,379.56 m³ per tonne for LNG and pipeline gas; F4 EI's 40 MJ/m³ gross. This line and
`tradeflows.units.STATUS` change together.

This record fixes the factors that holdout plan 1.0 requires "before any holdout run",
the same for reality and simulation, plus the factor from billion cubic metres to
million British thermal units that ADR 0041 (Decision 1) adds for gas payments. The code
that holds them is `tradeflows/units.py`. `tradeflows/tests/test_units.py` checks that
the table below and the module agree.

**Rules followed.**
- Every value comes from a page published by December 2024. The proof is an archived
  copy dated by then, plus the file's own creation date where it has one.
- No value was chosen by a score. TM1's January 2019 – April 2022 rule does not apply.
- No 2025–2026 trade data by origin was opened.
- The sha256 values are of the bytes read: the decoded body for the two pages the
  Wayback Machine served gzip-compressed (EI, EIA). Copies are saved outside git under
  `raw/conversion_factors/2026-11-09/`, below `corpus.data_root()`, each with a
  `.source.json` sidecar and a `manifest.json`.

## The factors

| Key | Constant | Value | Unit | Source | Owner choice |
|---|---|---|---|---|---|
| F1 | `BARRELS_PER_TONNE` | 7.32 | bbl per t (crude) | UN Energy Statistics Yearbook 2021, Table II | yes |
| F2 | `TONNES_LNG_PER_M3_GAS` | 7.2487e-4 | t per m3 (gas) | Canada Energy Regulator, Energy conversion tables, LNG section | yes |
| F3 | `M3_PER_CUBIC_FOOT` | 0.028317 | m3 per cf (gas) | Canada Energy Regulator, Energy conversion tables, Volume section | no |
| F4a | `GAS_GCV_MJ_PER_M3` | 40 | MJ per m3, gross (gas) | Energy Institute, Statistical Review of World Energy 2024 | yes |
| F4b | `MMBTU_PER_GJ` | 0.9478 | mmbtu per GJ | Canada Energy Regulator, Energy conversion tables, Energy terms | no |

Derived in code, not separate choices:

| Derived | Value | From |
|---|---|---|
| `M3_GAS_PER_TONNE` | 1,379.56 m³ per t | 1 / F2 (the page's own rounded inverse is 1,379.549; 0.0006% apart) |
| `MMBTU_PER_M3_GAS` | 0.037912 mmbtu per m³ | F4a × F4b / 1,000 |
| `MMBTU_PER_BCM` | 37.912 million mmbtu per bcm | F4a × F4b × 10⁶ |
| Implied energy per tonne of LNG | 52.30 mmbtu per t | `M3_GAS_PER_TONNE` × `MMBTU_PER_M3_GAS` (a check, not used) |

The plan's units follow by definition:
- kb/d = barrels ÷ days in the month ÷ 1,000;
- bcm = m³ ÷ 10⁹;
- kt = t ÷ 1,000.

ADR 0041's payments are:
- crude: kb/d × days × $/bbl ÷ 1,000;
- gas: bcm × `MMBTU_PER_BCM` × $/mmbtu ÷ 10⁶;
- soybeans and wheat: kt × $/t ÷ 1,000.

Each result is in $ million. The functions are in `tradeflows.units`.

## What the factors change, and what they do not

Every flow into China is scored from GACC data, which reports crude and gas in tonnes.
Each tonne converts with one factor, whatever its origin. The simulation's need is the
same converted total, lagged (owner decision (c)). So a factor scales `R`, `S` and the
need together for that series. It does **not** change:
- shares (1.1(b), C1, C2);
- directions;
- any measure divided by the link scale `σ_L`;
- the comparator, which works in shares of kilograms.

A factor matters in three places:
1. **Mixing sources with different units.** EIA's US barrels and cubic feet, OPEC's
   b/d and standard cubic metres, JODI's barrels, and capacities in bcm (ADR 0045) all
   meet China's tonnes.
2. **Payments and treasuries in $ million** (ADR 0041). F1 and F4 set these levels.
3. **Absolute levels** in reports.

F4 multiplies every gas payment by the same number, so it does not change the pooled
unit-free gap share (ADR 0041, Decision 6). It does scale gas gaps in $ million.

## F1. Barrels per tonne of crude: 7.32 (accepted)

**Source of record.** UN Statistics Division, *2021 Energy Statistics Yearbook*, Table II
"Selected conversion factors for crude oil and oil products". The row reads
"Conventional crude oil (average specific gravity)": 1,164 litres; 7.32 barrels;
0.02005 barrels/day; 1.164 cubic metres per metric ton.
- Page: <https://unstats.un.org/unsd/energystats/pubs/yearbook/2021/09ii.pdf>
- Archived copy read: <https://web.archive.org/web/20241231082500/https://unstats.un.org/unsd/energystats/pubs/yearbook/2021/09ii.pdf>
- sha256: `873a0fb7a5f23744df6abe44a842b6c079a459d0ac8b99faf8b26a2d4da5cbbd` (121,071 bytes).
- **Published by December 2024.** The PDF's creation date is December 19, 2023. The
  Wayback Machine first captured it on December 29, 2023, with the same content digest
  (`I632E7VF6TG5NIC7365I3E45IV4CFXL5`) as the copy read. The yearbook's index page,
  captured November 9, 2024, names the 2021 issue as the current edition:
  <https://web.archive.org/web/20241109081044/https://unstats.un.org/unsd/energystats/pubs/yearbook/>,
  sha256 `c12f19a05ab4b67d441d52b89c53636750663bc1ebc3502d2a381d6dfa3b3b85`.

**Correction to the earlier citation.** The code and the earlier trade-table and real-data world records
cited the *2023* Yearbook's Table II. That PDF was created December 12, 2025 and first
archived in 2026, after the December 2024 cutoff. Its sha256 is
`a51d6169d75383fe22b2251641b8f6aefc939ab6f24ad4dd2f57870d7cb925f9`, the same file the
four-commodity snapshot `2026-11-07` saves. It states the same 7.32. The value does not
change; only the source of record does. The snapshots keep their copy of the later
edition as a second witness to the same number.

**Alternatives.**

| Source | Value | Note |
|---|---|---|
| UN Energy Statistics Yearbook 2021, Table II (**recommended**) | 7.32 | World average for conventional crude; the publisher's PDF; already in every built table |
| Energy Institute, Statistical Review of World Energy 2024, "Approximate conversion factors" (PDF page 73; source under F4) | 7.33 | "Based on worldwide average gravity"; 0.14% above UNSD |
| Origin-specific factors (density of each origin's crude) | China's own 2024 Comtrade records imply 7.37–7.44 for Russian and 7.16–7.57 for US crude (`m5-crude-slice-sources.md`) | Not taken from any published table here; IEA and EIA country factors were not retrieved |
| Brent-specific, from its 38° API | about 7.53 (computed, `tradeflows/prices.py` `BRENT_PER_T_NOTE`) | Used only to state the bias of the Brent price per tonne |

**Recommendation: 7.32, one factor for every origin.**
- The simulation's need for crude has no origin. China's total tonnes become the need
  in kb/d, and a buyer fills that need from any partner.
- Per-origin factors would make the same tonne of need worth a different number of
  barrels depending on who supplies it. They would also move shares, which a single
  factor never does.
- 7.32 and 7.33 differ by 0.14%, about 0.3 kb/d on a 1 Mt month. Keeping 7.32 leaves
  every built table and test unchanged.
- **Bias.** Light crudes (US, much of Russia's ESPO) hold more barrels per tonne, so
  their kb/d are understated by up to about 3%. That is reported as a limitation.

**Owner choice:** one world factor (recommended) or factors by origin.

## F2. Cubic metres of gas per tonne, LNG and pipeline gas: 1 / 7.2487 × 10⁻⁴ (accepted)

**Source.** Canada Energy Regulator (CER), *Energy conversion tables*, section
"Liquefied Natural Gas (LNG)". The row reads "1.0 Cubic metres (m³) natural gas |
7.2487 x 10^-4 Tonnes (t) LNG". The inverse row reads "1.0 Tonnes (t) LNG | 1,379.549
Cubic metres (m³) natural gas". The section notes that its values are approximations
that "can vary with reference conditions and feed gas composition". The volume section
fixes cubic metres at 101.325 kPa and 15 °C.
- Page: <https://apps.cer-rec.gc.ca/Conversion/conversion-tables.aspx>
- Archived copy read: <https://web.archive.org/web/20241121114203/https://apps.cer-rec.gc.ca/Conversion/conversion-tables.aspx?>
  (November 21, 2024).
- sha256 `be2bc5f55c706c8d2077f36c220c4af9e4ff73ac68460477c322ea517a439e22` (55,193 bytes).
- **Same today.** The live page read on November 9, 2026 (sha256
  `3cf0ef89ed1807585a2ebff0c0cee7fcacd4ca30e7fa266b0babdcf64dd5e900`, the same file the
  four-commodity snapshot `2026-11-07` saves) has the same text as the archived copy,
  once the markup is removed. The build's reader (`read_cer_factor`) fails if the page
  stops stating the number.

**Alternatives.**

| Source | m³ per tonne | Note |
|---|---|---|
| CER, LNG section (**recommended**) | 1,379.56 | m³ at 15 °C, 101.325 kPa, stated on the same page; already in the built tables |
| Energy Institute, Statistical Review 2024, "Approximate conversion factors" (PDF page 73) | 1,360 ("1 million tonnes LNG = 1.360 billion m³ NG"; "1 bcm = 0.735 Mt LNG") | Standard m³ at 15 °C and 1013 mbar; 1.4% fewer m³ per tonne |
| Pure methane at 15 °C and 101.325 kPa (ideal gas law, computed here, not a published factor) | about 1,474 | An upper bound for lean pipeline gas; real pipeline gas carries some heavier components and nitrogen |
| GIIGNL Annual Report, IGU World LNG Report, IEA | not retrieved | No archived copy found at the URLs tried (GIIGNL 2024); IGU and IEA not tried |

**Recommendation: CER, for LNG and pipeline gas alike.**
- It states its reference conditions on the same page as the factor.
- Those conditions match the Energy Institute's standard cubic metres, so bcm from both
  sources are on one basis.
- It is the factor every built table already uses.
- **Pipeline gas.** No page published by December 2024 gives a separate tonne-to-m³
  factor for the gas China imports by pipeline. Leaner gas has more cubic metres per
  tonne. Against the methane bound, one factor understates pipeline bcm by up to about
  7%. It does so on every pipeline link alike, so shares do not move. This is reported
  as a limitation.

**Owner choice:** one factor for both gas series (recommended), or a separate
pipeline-gas factor if one can be sourced from a page published by December 2024.
Russian sources such as Gazprom report bcm at 20 °C, a different reference condition.
A cross-check of 2023 tonnes against such a figure would itself need an owner decision.

## F3. Cubic metres per cubic foot: 0.028317 (accepted)

**Source.** The same CER page and archived copy as F2, volume section: "1.0 Cubic feet
(cf) natural gas (@ 14.73 psia and 60° F) | 0.028317 Cubic metres (m³) (@ 101.325 kPaa
and 15° C)". Its inverse, 35.3147 cf per m³, is on the same page. It is used for EIA's
US gas totals in million cubic feet.

**Alternative.** Energy Institute 2024: "1 billion m³ NG = 35.315 billion ft³", that is
0.028317 m³ per cf. The two agree.

**Recommendation:** 0.028317 (no change). This is not an owner choice: the sources
agree, and the factor converts between two reference conditions.

## F4. Million British thermal units per billion cubic metres: 37.912 million (accepted)

This is ADR 0041's open factor. A gas volume in bcm turns into a payment at a $/mmbtu
reference price: Pink Sheet Japan LNG, or TTF as the pipeline-gas proxy. Both prices are
quoted per mmbtu of **gross** calorific value (GCV), so the energy content must be gross
too.

**Sources.**
- **F4a, gross energy per standard cubic metre.** Energy Institute, *Statistical Review
  of World Energy 2024* (73rd edition).
  - The natural-gas notes (PDF page 72) say its volumes are "standard cubic metres
    (measured at 15°C and 1013 mbar)" and are "standardised using a gross calorific
    value (GCV) of 40 MJ/m3".
  - The conversion table (PDF page 73) gives "1 billion m3 NG = 36.000 petajoules =
    34.121 trillion Btu".
  - The page states that "all fuel energy content is net or lower heating value". So
    36 PJ is the net equivalent of 40 MJ/m³ gross, the usual 0.9 ratio for natural gas.
  - PDF: <https://www.energyinst.org/__data/assets/pdf_file/0006/1542714/684_EI_Stat_Review_V16_DIGITAL.pdf>
  - Archived copy read: <https://web.archive.org/web/20241125223934/https://www.energyinst.org/__data/assets/pdf_file/0006/1542714/684_EI_Stat_Review_V16_DIGITAL.pdf>
    (November 25, 2024). PDF created July 26, 2024.
  - sha256 `f84d19453540db8a999e3c2c722458bca4abd003d58a43c34102da023eff9534`
    (3,406,145 bytes, decoded).
  - EI's downloads page links this PDF:
    <https://web.archive.org/web/20241203232430/https://www.energyinst.org/statistical-review/resources-and-data-downloads>
    (December 3, 2024), sha256
    `fc2827236899997a5c06c1cd8d756cc646687496f9464d056a8f2129878426b5` (decoded). EI's
    own site refused scripted requests in the trade-table work (HTTP 403), so the archived copy
    is the one read.
- **F4b, gigajoules to mmbtu.** The CER page under F2, section "Energy Terms": "1.0
  Gigajoules (GJ) | 0.9478 Million British thermal units (MMBtu)". EI's "1 British
  thermal unit = 1.055 kJ" gives 0.9479.

Result: 40 MJ/m³ × 0.9478 mmbtu/GJ = 0.037912 mmbtu per m³, or **37.912 million mmbtu
per bcm (gross)**.

**Alternatives.**

| Source | Million mmbtu per bcm | mmbtu per tonne of LNG at F2 | Relative to the recommendation |
|---|---|---|---|
| EI 2024, GCV 40 MJ/m³, with CER's GJ-to-mmbtu (**recommended**) | 37.912 | 52.30 | — |
| EIA, *Units and calculators explained*: "1 cubic foot of natural gas = 1,036 Btu" (US consumption, 2023, gross; Monthly Energy Review, August 2024), × 35.3147 cf per m³ | 36.586 | 50.47 | −3.5% |
| CER, approximate energy content: "1.0 Cubic metres (m³) natural gas, 0.0373 Gigajoules (GJ) (Based on 1000 Btu/cf)", that is 0.0353 mmbtu per m³ | 35.315 | 48.72 | −6.9% |
| EI 2024 as printed, "1 billion m3 NG = 34.121 trillion Btu" | 34.121 (net) | 47.07 | −10%; **wrong basis** for prices quoted gross |
| GIIGNL or IGU "about 52 mmbtu per tonne of LNG" | — | — | Not retrieved; not used |

Sources of the alternatives:
- EIA page: <https://www.eia.gov/energyexplained/units-and-calculators/>, archived
  copy read <https://web.archive.org/web/20241202233941/https://www.eia.gov/energyexplained/units-and-calculators/>
  (December 2, 2024), sha256 `32f5b6b3914131553daeb32d25d8fbc0fe2527a9fee6743f939d14dd6a378ab3`
  (decoded).
- CER: the F2 copy.

**Recommendation: 40 MJ/m³ gross (EI), 37.912 million mmbtu per bcm.**
- **It is gross**, like the prices it multiplies. EI's printed 34.121 is net, and using
  it would understate every gas payment by 10%.
- **Its volume basis is F2's.** EI's bcm are standard cubic metres at 15 °C and 1013
  mbar. CER's m³ are at 15 °C and 101.325 kPa, the same conditions.
- **It is a world convention**, not one country's consumption mix (EIA) or a round
  1,000 Btu per cubic foot (CER).
- **The tonne of LNG comes out at 52.3 mmbtu.** That is close to EI's own LNG row
  converted to gross (46.405 trillion Btu net per Mt × 40/36 = 51.6 mmbtu per t). The
  CER convention would put a tonne of LNG at 48.7 mmbtu.
- **Limitation.** Real gas differs by source. Lean pipeline gas is below 40 MJ/m³;
  rich LNG is above. One factor prices every bcm of a series alike, so the payment for a
  bcm is off by the gap between the real and the standard GCV. That is reported as a
  limitation.

**Owner choice:** EI's 40 MJ/m³ gross (recommended), EIA's 1,036 Btu per cubic foot, or
CER's 1,000 Btu per cubic foot. Any of them scales every gas payment, treasury and gas
gap in $ million by one number. None changes a flow, share or score.

## Not conversion factors (recorded so they are not mistaken for open choices)

- **Reporting units.** GACC reports 10,000 t and US$1,000, PSD 1,000 t, and JODI kt and
  kbbl. These are the publishers' own unit cells (`tradeflows/commodities/__init__.py`),
  not judgments.
- **Days in a month.** Calendar days (`tradeflows.units.days_in_month`). A crude rate
  of `x` kb/d over a month of `n` days moves `x × n` kb (ADR 0041, "Stocks are
  volumes").
- **OPEC's "million standard cubic metres".** The bulletin does not state its reference
  conditions (the build manifest says so), and the four-commodity tables add these
  volumes to F2's cubic metres as if they were on the same basis. That assumption is
  left as it is and named here.
- **China's "wheat and wheat flour" from 2025.** This is a definition break, not a unit
  factor. Whether to adjust it is an open owner decision (`m6-four-commodity-sources.md`).
  No flour-to-grain factor is applied.
- **Price per tonne of Brent.** This uses F1. `tradeflows/prices.py` states its bias
  (`BRENT_PER_T_NOTE`). Gas prices stay in $/mmbtu; the price table has no gas price per
  tonne.

## Saved copies

All are under `raw/conversion_factors/2026-11-09/`, retrieved November 9, 2026, with
`.source.json` sidecars and `manifest.json`.

| File | Archived copy | sha256 |
|---|---|---|
| `unsd/energy_statistics_yearbook_2021_table_ii.pdf` | 2024-12-31 | `873a0fb7a5f23744df6abe44a842b6c079a459d0ac8b99faf8b26a2d4da5cbbd` |
| `unsd/energy_statistics_yearbook_index_20241109.html` | 2024-11-09 | `c12f19a05ab4b67d441d52b89c53636750663bc1ebc3502d2a381d6dfa3b3b85` |
| `cer/conversion-tables_20241121.html` | 2024-11-21 | `be2bc5f55c706c8d2077f36c220c4af9e4ff73ac68460477c322ea517a439e22` |
| `ei/statistical_review_2024.pdf` | 2024-11-25 | `f84d19453540db8a999e3c2c722458bca4abd003d58a43c34102da023eff9534` |
| `eia/units-and-calculators_20241202.html` | 2024-12-02 | `32f5b6b3914131553daeb32d25d8fbc0fe2527a9fee6743f939d14dd6a378ab3` |

## Owner choices

1. **F1:** one world factor, 7.32 (recommended), or factors by origin.
2. **F2:** one factor for LNG and pipeline gas, CER's 1,379.56 m³ per tonne
   (recommended), or a separate pipeline-gas factor if one can be sourced from a page
   published by December 2024.
3. **F4:** the gas energy content: 40 MJ/m³ gross from EI (recommended), EIA's 1,036 Btu
   per cubic foot, or CER's 1,000.
4. **Acceptance:** accept this record as a whole. `STATUS` then becomes `accepted`, and
   holdout plan TM6's stage-2 list marks the conversion factors as fixed.

**Decided by the owner, November 10, 2026:** 1, one world factor, 7.32; 2, CER's
1,379.56 m³ per tonne for both; 3, EI's 40 MJ/m³ gross; 4, the record is accepted
(`docs/research/stage2-owner-decisions.md`, A11).
