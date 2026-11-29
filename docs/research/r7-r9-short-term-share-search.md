# R7/R9: the short-term-contract share, source search (November 8, 2026)

**The question.** The owner's rule (ADR 0042, Decision 6, decided November 8,
2026) needs a page published by December 2024 that states the share of Russia's
2024 gas exports to the EU that ran under short-term contracts, for LNG and for
pipeline gas. If no such page exists, R7's and R9's in-window phases are text only.

**Verdict: none found, for LNG or pipeline gas.** No page published on or before
December 31, 2024 that was found states a short-term or spot share of Russia's
2024 exports to the EU. The closest pages give 2023 LNG figures, from which a
share can be computed but is not stated. For pipeline gas only qualitative
statements were found.

**Consequence, per the owner's rule:** R7 and R9 are text only inside the window.
That change to plan 2.7 and ADR 0042 is applied in a separate change, not in
this note. The open question below on the 2023 figures remains the owner's.

## How the search was done

- A Claude subagent ran about 22 searches and fetches on November 8, 2026, under a
  brief that allowed only pages published by December 2024. It read Wayback copies
  where possible, saved each copy and hashed it. The main session then checked the
  hashes and the GIIGNL and ACER passages below against the saved copies.
- **Search queries:**
  1. ACER Russian LNG EU short-term contracts share long-term 2024
  2. Russian LNG Europe 2024 spot share "long-term contracts" Yamal percent spot
     cargoes IEEFA OR Kpler OR ICIS
  3. GIIGNL annual report 2024 spot and short-term LNG trades by exporting
     country Russia
  4. 2024 Russian LNG Europe "spot" share percent "long-term" Novatek Yamal
     analysis sanctions 14th package transshipment
  5. IEEFA 2024 Russian LNG spot contracts EU share ban (ieefa.org only)
  6. Russian LNG Europe spot cargoes share term contracts 2024 (kpler.com,
     oxfordenergy.org, bruegel.org, icis.com)
  7. "Russian LNG" Europe 2023 "spot market" percent of imports "long-term
     contracts" analysis published 2024 Global Witness OR CREA OR Kpler
  8. Russian pipeline gas EU 2024 long-term contracts share TurkStream Ukraine
     transit (oxfordenergy, bruegel, acer, iea, ec.europa.eu)
  9. Kpler 2024 Russian LNG Europe spot volumes share term deliveries Yamal
     analysis (kpler.com, spglobal.com, naturalgasintel.com)
- **Blinding exposure (owner should know).** The search tool's own result
  summaries carried figures that were not asked for and whose pages were never
  opened:
  - spot shares for 2024, attributed to publications of January and February 2025;
  - statements on Russian LNG volumes and shares in 2025 and 2026.

  The subagent did not record or use them, and they are not in its report or in
  this note. The main session did not see them. They are by-origin statements about
  the test window, seen in search snippets by a subagent. Whether that matters for
  TM6 is the owner's call.

## Near-misses

### A. GIIGNL Annual Report, 2024 edition (covers 2023): LNG

- **URL:** https://giignl.org/wp-content/uploads/2024/06/GIIGNL-2024-Annual-Report-1.pdf
- **Read from:** https://web.archive.org/web/20240904143217/https://giignl.org/wp-content/uploads/2024/06/GIIGNL-2024-Annual-Report-1.pdf
  (the direct request returned GIIGNL's "Page introuvable" page).
- **Published:** June 2024. The evidence is the upload path `/2024/06/` and the
  PDF's CreationDate of 2024-06-12.
- **sha256:** `2540b01a42999e3ad0b1392d0093183f8693846410696694b0f3cb17c5b91652`
- **Passage.** The table is titled "Spot and short-term quantities* (in MT)
  received in 2023". Its footnote reads "* Quantities delivered under contracts of
  a duration of 4 years or less".
- **What it gives.** Short-term volumes by importing country from Russia, next to
  the all-contracts table. The subagent's arithmetic gives:
  - about 42% short-term for the EU countries listed (5.43 of 12.99 MT);
  - about 47% for all of Europe, which includes Türkiye and the UK (6.8 of 14.4 MT).

  GIIGNL does not state either share. The main session did not recheck the table
  rows.
- **Why it does not qualify:**
  - It covers 2023, not 2024.
  - It is LNG only.
  - It counts gross deliveries.
  - It classes volumes by the importer's contract, so portfolio resales of Yamal
    long-term volumes can show as short-term.
  - "Short-term" means four years or less. The EU's ban defines its own threshold.

### B. ACER, "Analysis of the European LNG market developments", 2024 Market Monitoring Report (covers 2023): LNG

- **Web page:** https://www.acer.europa.eu/monitoring/MMR/LNG_market_developments_2024
  - Snapshot: https://web.archive.org/web/20241127022521/https://www.acer.europa.eu/monitoring/MMR/LNG_market_developments_2024
  - sha256 `f251fc15423eed54443b85193833c88a455fac720212be103d825ddb63cc8dac`
- **PDF:** https://www.acer.europa.eu/sites/default/files/documents/Publications/ACER_2024_MMR_European_LNG_market_developments.pdf
  - Fetched from ACER: sha256 `d137aca3749cc69a166df8e0546be93a3241df3cb87594b1fbe7b843396f3b83`.
  - Its first 1 MiB matches the Wayback capture of 2024-05-30, which is cut off at
    1 MiB.
- **Published:** April 2024. The PDF's ModDate is 2024-04-18.
- **Passages.**
  - "According to Table 1, long-term volumes committed with Yamal LNG for
    deliveries to Europe account for more than 11 bcm."
  - Russian LNG to Europe was mostly from Yamal, "which contributed over 16 bcm
    out of a total of 18 bcm".
  - From the web page: "In 2023, EU imported 18 bcm of Russian LNG, mostly via
    long-term supply agreements signed before 2022."
- **What it gives.** A bound only, computed by the subagent: at most about 39% of
  the 18 bcm was not under committed long-term volumes.
- **Why it does not qualify:**
  - It covers 2023.
  - The long-term figure is contracted volume, not deliveries.
  - No short-term share is stated.
- **The report's slides** state the long-term/spot split for all EU LNG imports
  in 2023, not Russia's share.
  - Snapshot: https://web.archive.org/web/20240618/https://acer.europa.eu/sites/default/files/documents/Publications_annex/ACER_2024_MMR_European_LNG_market_developments_PPT.pdf
  - sha256 `945e5d30107f078e5896199b677bca0cb8d15561403593a1cd741ffc5238737b`

### C. Bruegel, "The end of Russian gas transit via Ukraine and options for the EU" (October 17, 2024): pipeline gas

- **URL:** https://www.bruegel.org/sites/default/files/2024-10/the-end-of-russian-gas-transit-via-ukraine-and-options-for-the-eu-10390_5.pdf
- **sha256:** `09810eb6d036a9e2fb5f7263feab77fa7fae28ebab58c69ff3d60ea21551b6f9`
- **What it says.** Most Russian gas to Austria, Hungary and Slovakia is under
  long-term contracts with Gazprom.
- **Why it does not qualify:** no number, and only the transit countries.

### D. Checked, with no share

Each was read in its 2024 copy.

| Page | Date | sha256 |
|---|---|---|
| OIES Insight 156, "EU sanctions on Russian LNG: choices and consequences" (lists long-term offtakers only) | July 2024 | `9f881b24c27adfdb4de3c0dd7256f1af5b85955aa57a4af0f98ba7a1e78c948a` |
| OIES, comment on the Uniper–Gazprom arbitration (qualitative) | June 2024 | `835fec90bac9c7359cba2dcbc511cf84fc9e319f5f1ea0812ec340cf00f478e9` |
| CREA, Russian LNG | April 2024 | `a5fb3aad6b92a918b75e486efcfcd8b19f20c51f7c29d1dac773419250496fe6` |
| Kpler blog on the EU's 14th package (Wayback 2024-06-18) | June 2024 | `730ffa3b86ca3fc3cd1ccbb1eeedbffddc6ac8bb5b25429d81c3422ca36f01f9` |
| Reuters analysis via Cyprus Mail (Wayback 2024-05-22): some buyers stopped spot purchases; no share | April 4, 2024 | `51e1a795cb836874f42aff1315e9b8f846eae06bba04282069c12779dec82531` |
| Offshore Technology on the ACER report (Wayback 2024-05-18) | May 2024 | `2d0307f00369f5c481cfb5feb3719f1938af87c29918164497680a3bba5589a2` |
| IEEFA European LNG Tracker (Wayback 2024-03-13, 06-11, 09-01): no contract type | 2024 | `65f4ab5a…`, `3cd93e74…`, `929548fc…` |

### Not opened (published after December 2024)

The following came up in searches and were not opened:
- High North News on EU imports of Russian LNG in 2024;
- IEEFA's and LNG Industry's February 2025 items on Europe's LNG imports;
- Euromaidan Press, January 2025;
- Cyprus Shipping News, January 3, 2025;
- ACER's 2025 LNG report, its 2026 report on Russian gas imports and its news
  item on remaining Russian contracts;
- OIES papers from 2025;
- Greenpeace, September 2025;
- GIIGNL's 2025 report;
- 2025–2026 news items.

## For the owner

1. **No qualifying page was found,** so by the rule R7 and R9 are text only inside
   the window. A separate change applies this to plan 2.7's engine column and ADR 0042's
   table.
2. **Should a 2023 figure count?** GIIGNL's June 2024 report gives 2023
   short-term volumes from which a share can be computed (about 42% for the EU
   countries listed). The rule names Russia's 2024 exports and a stated share, so
   as written it does not count. Accepting it would be a change to the rule.
3. **The search-snippet exposure** described under "How the search was done".

**Owner decisions, November 10, 2026** (`docs/research/stage2-owner-decisions.md`, A14
and A15): 2, the rule is kept as written, so GIIGNL's 2023 share does not count and R7
and R9 stay text only inside the window; 3, the record stays and the results flag
RU→CN LNG and RU→CN pipeline gas as exposed to this search.
