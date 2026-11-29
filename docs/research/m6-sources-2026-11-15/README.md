# Open values of the real-data world: sources and owner decisions (November 15, 2026)

Four delegated searches looked for the pages that the accepted real-data world ADRs
(0041, 0042, 0045) still needed. Their full notes are in this folder:

- `access.md`: pipeline-gas links, Iran's LNG exports and Iran's crude buyers (ADR 0042 Decision 5);
- `china-tariffs.md`: China's additional tariffs on US goods in force on July 1, 2021 and July 1, 2024;
- `band-delta.md`: the price band width (ADR 0041 Decision 3), Russia's crude discount δ and the pipeline-gas transport spread (ADR 0042);
- `pipeline-gas-spread.md`: the pipeline-gas τ from Comtrade with China's five pipeline suppliers (no positive value; stays provisional);
- `storage.md`: a recheck of every storage figure on its page, the missing storage figures and the WASDE archive (ADR 0045).

The searches were done by AI agents. Each note says which pages were opened and
which were seen only as a search snippet.

## Owner decisions, November 15, 2026

1. **Band width ±35%** (ADR 0041 Decision 3). The largest discount found on a page published by
   April 2022 is Urals delivered to northwest Europe at $34.85/bbl below Dated Brent ($99.90) on
   April 8, 2022: 34.9% (IEA Oil Market Report, April 13, 2022). The owner chose ±35%, the
   width that covers it. The engine stores band points as whole percents, so the points are
   65, 82, 100, 118 and 135% of `W(t−1)` (82.5 and 117.5 rounded half-even). This replaces the
   proposed ±30% (70, 85, 100, 115, 130).
2. **Russia's crude discount δ = 0.14** (ADR 0042 Decision 5): the July–December 2024 mean
   (13.4%) of one minus the Economy Ministry's monthly Urals tax price over EIA's Europe Brent
   spot. The page with the full set (Interfax) is dated January 9, 2025. The owner accepted
   the value, but asked that the monthly notices published during 2024 be cited before δ is
   frozen. δ applies only to the holdout window.
   **Done (November 15):** each month July–November 2024 is cited from a page published in 2024
   (`delta-2024-pages.md`). Against Dated Brent from the same 2024 pages the mean discount is
   13.9% (13.8% against EIA's monthly Brent), so δ = 0.14 holds. August's Urals price is
   $70.27 (Ministry notice and Reuters); an Interfax page of October 1, 2024 prints 72.07, a
   digit swap. December's price was published in January 2025 and is left out.
3. **The AI recheck counts as ADR 0045's second reader** for storage figures. This is a
   recorded deviation from ADR 0045, like decision A6 for the event texts. A figure confirmed
   on its page by the November 15 search loses the provisional label.
4. **Oil and gas vintage fallback** (ADR 0043 Decision 4). Try EIA's archived editions first, as
   the ADR names. If they do not give Russia's and Iran's figures, use the latest OPEC
   bulletin published before the month, labeled estimated: that edition's figure for the
   cell's year, or its latest year when it does not yet hold that year. An edition covers the
   years before its own, so the previous year's figure is used once that year's edition is out
   (rounds from October 2021 use 2020; rounds of July – September 2021, before the 2021
   edition's September 30 launch, use the 2020 edition's 2019 figure).
   **Built.** EIA cannot serve: the Short-Term Energy Outlook gives no Russian or Iranian exports or
   imports, and International Energy Statistics keeps no dated past versions
   (`opec-vintages.md`, part 3). The launch dates of editions 2019–2025 and the Russia and Iran
   rows of editions 2019–2024 are transcribed in `opec-vintages.md`; the 2025 edition's rows
   are the ones already in `tradeflows/commodities/sources.py`. The editions launched mid-month
   (2021: September 30), so each first applies the following month. The 2023 and 2024 launch
   dates rest on news reports and launch notices, not OPEC press releases. Later editions
   revise some figures a lot (Russia's 2023 gas exports: 175,745 million m³ in the 2024 edition,
   137,130 in the 2025 edition); the rule uses the edition, not the latest revision.

## What the build now uses

- **Access table:** all 170 rows are sourced (label `estimated`). The five pipeline-free pairs
  rest on EIA pipeline-partner lists in which the other country is absent. Iran's LNG closure
  rests on EIA's statement that Iran trades all its gas by pipeline; no page states "no
  liquefaction plant". Iran's crude to `W` is closed on EIA's Iran briefs of 2021 and 2024
  ("nearly all" to China and Syria in 2020; nearly 90% to China in 2023).
- **China's tariffs on US goods** (same on both dates): crude 2.5%, LNG 25%, pipeline gas 25%,
  soybeans 27.5% (line 12019010, yellow soybeans; other soybean lines differ), wheat 25%. A
  window that starts in another month keeps the row provisional.
- **Storage:** see `DAYS` in `tradeflows/world_inputs.py`. Grain cells now use the all-grain
  capacity split by stocks (US, China, Russia), with WASDE-655 (December 2024) values where
  WASDE lists the country. New days of use: Russia gas 54, Iran gas 5, Russia crude 27
  (Transneft's tank capacity, which includes products, so an upper bound for crude).

## Iran's seasonal profile (ADR 0043 Decision 5)

Built in `tradeflows/seasonal.py` from 84 Comtrade requests (one per month, 2015–2021,
partner Iran, HS 1001, 1201 and 2709). Mean calendar-month shares, January to December:

| Series, Iran's side | Shares (Jan … Dec) |
|---|---|
| crude exports | .088 .068 .092 .096 .069 .055 .083 .055 .074 .061 .054 .205 |
| soybean imports | .066 .055 .083 .134 .090 .141 .100 .094 .051 .052 .057 .076 |
| soybean exports | .119 .045 .036 .090 .059 .088 .067 .027 .092 .201 .074 .101 |
| wheat imports | .124 .084 .161 .105 .119 .090 .046 .050 .048 .068 .061 .043 |
| wheat exports | .034 .059 .280 .075 .012 .016 .086 .142 .002 .006 .197 .093 |

Partner records are a lower bound on Iran's trade (reporters that filed nothing are absent),
but only their timing is used here.

## Owner decision 5 (November 15, 2026): PSD where WASDE has no row

The October 2026 PSD download is accepted, as a recorded deviation from the vintage rule,
for the cells no WASDE edition can serve: Russia's soybean need and sell, and the storage
days of Russia's soybeans and Iran's soybeans and wheat.

## Value-only LNG months

Russia's LNG imports in April and July 2020 and November 2021 have a dollar value but no
volume. They take the LNG Russia's partners recorded that year (the tables' rule for LNG,
`resolve.py` step 5), split by value. Partner records are a lower bound: November 2021 gets
0.3 kt against Russia's own $24.9 million.

**Owner decision, November 16, 2026.** When no partner recorded any LNG with the country in
that year, a value-only month counts as zero, labeled estimated, with its dollar value in the
note (Russia's April and July 2020: $14,989 and $12,195). When the country's own months with a
volume already exceed what partners recorded, the partner data cannot size the month, and it
stays provisional.

## Russia's wheat from WASDE

Russia's wheat need and sell for rounds February – April 2022 use the WASDE edition released
before the round (WASDE-620, 621 and 622), minus the marketing year's resolved months, spread
evenly; see `wasde-russia-wheat.md`.

## Still provisional (development window, 1 cell)

- **The pipeline-gas transport spread.** No page publishes a margin (the search found only
  engineering estimates of about 2–5%). Comtrade with China's five pipeline suppliers gives
  only two partner-years (Kazakhstan and Myanmar 2015), both with China's CIF unit value below
  the partner's FOB, and both data artefacts, so τ would be −0.123; see
  `pipeline-gas-spread.md`. A positive value needs China's own measured quantities (for
  example China Customs releases) or the owner's acceptance of an engineering estimate.
