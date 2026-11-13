# Open owner decisions before stage 2 and the holdout runs

**Date:** November 10, 2026. **Status:** the owner decided A1–A5, A7–A12 and A14–A19 on
November 10, 2026, and A13, B1, B2, B4, readings 16–40 and the October crude merge on
November 12, 2026 (next sections). B3 was decided November 10 (PR #82). A6 was
decided November 12, 2026: no second reader (below). Nothing on this list is still open. The list below is kept as it was put to the owner. It collects every open owner choice that blocks Milestone 3's stage 2
(holdout plan, Section 7, TM6) or the holdout runs, from `STATUS.md`, the plan, the
research records, `holdout_scoring/README.md` and the Fine-Tuning Roadmap's "Open
decisions" table (read November 10).

Each item gives:
- **Where:** where the choice is recorded;
- **Options:** the options as recorded there;
- **Recommended:** the recorded recommendation, or "none recorded";
- **Blocks:** what waits on it.

Sections A and B are owner choices. Section C lists work that also blocks the runs but
is not an owner choice, so it is not mistaken for one.

## Owner decisions, November 10, 2026

The owner went through the list with Claude and chose as follows. Each was put with the
recommended option first.

| # | Decision | Applied in |
|---|---|---|
| A1 | The column as is; M1 (a), M2 (a), M3's wording, M4 (a) | Plan 1.1(e), 1.1(g), 2.7; `holdout_scoring/sanctions.py` (`engine-closed` rows); engine-column check |
| A2 | The six texts without a quote, each a recorded deviation from ADR 0044 | `holdout_event_texts.json` (`deviations_accepted`); `event_texts.py` |
| A3 | The seven added measure types accepted | Checklist |
| A4 | The same-day effects dropped from H1 v2 and H4 | `holdout_event_texts.json` (`holdout-event-texts-4`) |
| A5 | "Impartially" stays out of H2's text | Checklist |
| A6 | The second reader is a person the owner will name | Superseded November 12: no second reader |
| A7 | UANI method notes by the filtered read (option 1), approved under TM6 | UANI record; read done November 12 (destination rule, revisions and exact unit not in the kept prose) |
| A8 | UANI vintage from Wayback copies | UANI record |
| A9 | Ask UANI for written permission | Revised November 12: the owner judges the use fits the terms (below) |
| A10 | SHIP Act method notes by options 1 and 2, approved | SHIP Act record; both reads done November 12 (no licence marking on the Vortexa tables) |
| A11 | F1 7.32, one factor; F2 CER 1,379.56 m³/t for both; F4 EI 40 MJ/m³; record accepted | `tradeflows/units.py` (`STATUS = "accepted"`); factors record |
| A12 | The known-events list is frozen before any holdout run (TM6) | Plan TM6 |
| A13 | H2: "partly anticipated" chosen; **held, not applied** (below). The other labels stay as the table has them | — |
| A14 | Keep the record; flag RU→CN LNG and pipeline gas as exposed | R7/R9 record; plan TM6 |
| A15 | The R7/R9 rule kept as written: the 2023 share does not count | Plan 2.7; R7/R9 record |
| A16 | (b): keep the record; flag US→CN wheat as exposed | Plan TM6 record |
| A17 | Drop the empty-import cell from every side and run | `holdout_scoring/confirmatory.py` and `estimate_crude.py`; README reading 1; plan ME1 |
| A18 | Readings 2–15 confirmed as written; reading 13: R9 stays available and scored | `holdout_scoring/README.md` |
| A19 | Close T1's, T5's and T6's notes; T5's suspension with no end date in the window, (a) | `holdout_events.json` (`holdout-events-7`) |

**A13 is held.** H2's "partly anticipated" rests on two **2025** signals, NSPM-2
(February 4, 2025) and a Reuters report (March 6, 2025), from the January–June 2025
search. The table's labels count only public signals up to December 31, 2024 (plan
3.3, step 5), and the owner kept the proposed "anticipated by what the model read in
2025" field on file without adopting it (November 7, 2026). Neither signal was found in
the STEM-Heavy Crawl's pages (plan 3.3, step 5). The event table also refuses an
anticipated label whose signal is dated after the cutoff. Item A13 above did not say
the signals were from 2025. So H2 stays "surprise" until the owner either confirms the
change knowing this (which would mean adopting a 2025 scope for H2 alone, or for every
label) or keeps the table.

## Owner decisions, November 12, 2026

The owner took every recommended option after the open items were explained.

| # | Decision | Applied in |
|---|---|---|
| A13 | **H2 stays "surprise".** Every label keeps one rule: public signals up to December 31, 2024. No exception for H2 and no 2025 scope. The other labels stay as the table has them | Event table unchanged; this file |
| — | **R5, R6 and R7's RU→CN crude rows (October 2025) give one compliance change**, by the same reasoning as M4: their windows are the same three months | `holdout_scoring` README, reading 25 (confirmed); plan 2.7 |
| — | **`holdout_scoring` readings 16–40 confirmed as written** (readings 2–15 were confirmed November 10) | `holdout_scoring/README.md` |
| B1 | **The four source conflicts: each proposal accepted.** Iran's LNG exports from the partner mirror in every year; Iran's pipeline-gas imports from OPEC's bulletin in every year; Iran's 2018 pipeline-gas exports from the bulletin; Russia's pipeline gas 2010–2015 from the bulletin. **PSD months to December 2024 from a 2024/25 marketing year: option (c)**, spread the last complete marketing year (2023/24) instead. **China's wheat: option (b)**, add China's HS 1101 (wheat flour) world totals to 2010–2024 so both periods include flour. The 14 cells with no source stay missing | Built November 12: the `2026-11-12` trade tables (`docs/research/m6-four-commodity-sources.md`, "Missing and quality flags"; branch `claude/b1-trade-table-rebuild`) |
| B2 | **Russia's and Iran's 2025–2026 energy totals: (a), with (b) as the fallback.** World totals only from unofficial sources (company reports, the IEA's monthly headlines), labeled estimates, each source checked first to show no by-destination figure; where no clean source exists for a series, repeat its 2024 monthly pattern, labeled a stand-in | `tradeflows/energy_fill.py`; `b2-russia-iran-energy-totals-sources.md` (November 12, 2026) |
| B4 | **The neutral corpus matches the country corpora's topic shares**, so C2 measures viewpoint, not topic mix | Not built yet: the neutral corpus rebuild |
| A9 | **The owner judges that non-commercial research use of UANI's monthly estimates fits its terms**, and writes to UANI as a courtesy. The storage rules stay: values outside git and exports, derived scores only, UANI cited | UANI record |
| A6 | **No second reader.** The event texts are not checked by a second person; the phrase scan and the file's validation stay, and the owner freezes the file. A recorded deviation from plan 3.7, TM6 and ADR 0044 | `holdout_event_texts.json` (no `second_reader` field); `event_texts.py` (a frozen file is served); plan 3.7 and stage 2; ADR 0044 |

## Summary

| # | Decision | Blocks | Recommended |
|---|---|---|---|
| A1 | Confirm plan 2.7's engine column, and M1–M4 | Stage 2 (2.7, 1.1g) | Column as is; M1(a), M2(a), M3 wording, M4(a) |
| A2 | Six quote deviations in the event texts | Stage 2 (event-text freeze) | None recorded |
| A3 | Seven added measure types | Stage 2 (event-text freeze) | None recorded |
| A4 | Effects reported on the page's own date (H1 v2, H4) | Stage 2 (event-text freeze) | None; the draft keeps them |
| A5 | H2's text: keep or restore "impartially" | Stage 2 (event-text freeze) | None recorded |
| A6 | The second reader, and freezing the event-text file | Stage 2 | — (owner's step) |
| A7 | UANI method notes | Stage 2 (6b step 1) | Not option 3; no choice between 1 and 2 |
| A8 | UANI vintage access route | Stage 2 (6b step 1) | None recorded |
| A9 | UANI licence judgment or permission | Stage 2 (6b step 1); ME2's secondary | Ask UANI (the "safe route") |
| A10 | EIA SHIP Act report: method notes (record made Nov 10) | Stage 2 (6b step 1) | Options 1 and 2, with approval |
| A11 | Conversion factors F1, F2, F4 and acceptance | Stage 2 (1.0); the engine's units | 7.32 one factor; one gas factor; EI 40 MJ/m³ |
| A12 | Freeze the known-events list, and when | Stage 2 (6a step 6); event scores | TM6: before any run |
| A13 | H2's anticipation label (and other "may prefer" labels) | Stage 2 (labels in 3.3) | H2: "partly anticipated" suggested; table keeps "surprise" |
| A14 | R7/R9 search-snippet exposure | Stage 2 (TM6 blinding record) | None recorded |
| A15 | GIIGNL's 2023 LNG share for R7/R9 | 2.7 (would change R7/R9 to enforced) | Rule as written: does not count |
| A16 | PSD bulk-file download record | Stage 2's "nothing downloaded" statement | None recorded |
| A17 | Rule for an empty simulated import | C1, C2 (scorer) | None recorded |
| A18 | `holdout_scoring` readings 2–15 | C1, C2 and secondaries (scorer) | The readings as written |
| A19 | T6's MOF notices (N5): close the T1, T5, T6 event notes; encode T5's suspension | Event table; the rule table (ADR 0042 Decision 5), so the runs | Close the notes; (a) T5's rows with no end date in the window |
| B1 | Trade-table flags (PR #66) and missing cells | Engine inputs, so the runs | A proposal per flag |
| B2 | Source for Russia's and Iran's 2025–2026 energy trade | Engine inputs, so the runs | None recorded |
| B3 | Training recipe and the Q&A system turn | Country adapters, so the runs and the adapter probes | **Decided Nov 10:** rank 64, 4e-4, two passes, stage 1 only; the Q&A system turn waits for a Q&A stage |
| B4 | Neutral corpus: match topic shares or tags only | Neutral adapter, so the runs | None recorded |

## A. Milestone 3, stage 2

### A1. Plan 2.7's "Engine (ADR 0042)" column

- **Where:** `docs/research/stage2-engine-column-check.md` (this PR); plan 2.7; ADR
  0042, Decision 6.
- **Options:** confirm the column row by row as it stands. Then decide four points the
  check found:
  - **M1.** H4 "as H1" also limits world-market LNG, which H4 does not score, inside
    H3's W→CN LNG post-window. (a) Keep crude and LNG, and add a 1.1(e) note; (b)
    crude only.
  - **M2.** T7 and S8 count in 1.1(g) on IR→CN crude while H1/H2 close the link. (a)
    Exclude them from 1.1(g); (b) keep them, labeled "rule-driven", and report them
    apart; (c) no change.
  - **M3.** S4 and S5 are never shown (no dated page). Change the column's wording to
    say so.
  - **M4.** R10 and R7/R9 have the same April–June window on RU→CN LNG. (a) One
    compliance change for all three; (b) keep R10 separate, with a note.
- **Recommended:** the column as is; M1 (a), M2 (a), M3's wording, M4 (a).
- **Blocks:** stage 2's 2.7 confirmation; the 1.1(g) code (not built yet).

### A2. Six quote deviations (event texts)

- **Where:** `tradeflows/holdout_event_texts.json`, `deviations_pending`;
  `docs/research/event-texts-second-reader-checklist.md`, "Owner decisions" 1.
- **Options**, for each of T2, T4, T6, H1 v1, H1 v2 and H4:
  - accept the text with no quote (a recorded deviation from ADR 0044);
  - allow a longer text;
  - allow a clause instead of a whole sentence;
  - drop a part.

  For T6, dropping the executive-order part would let a 16-word fact-sheet sentence
  fit.
- **Recommended:** none recorded.
- **Blocks:** the event-text freeze (3.7; TM6 stage 2).

### A3. Seven added measure types

- **Where:** checklist, "What the file holds" and "Owner decisions" 2;
  `tradeflows/event_texts.py`, `MEASURES`.
- **Options:** accept the seven types the template adds to ADR 0044's seven, or revise
  them:
  - tariff reduction;
  - sanctions package;
  - reimposition of sanctions;
  - purchase commitment;
  - blockade;
  - shipping disruption;
  - membership change.

  Changing them changes the template, so every text must be re-rendered.
- **Recommended:** none recorded. The second reader checks them as item G8.
- **Blocks:** the event-text freeze.

### A4. Effects reported on the page's own date

- **Where:** checklist, "Owner decisions" 3. Plan 3.7 (re-freeze 1) forbids "later
  effects".
- **Options:**
  - keep H1 v2's "reduced flows" and H4's "near-standstill", as effects the page
    reports on its own date;
  - drop them.
- **Recommended:** none recorded. The draft keeps them.
- **Blocks:** the event-text freeze.

### A5. H2's text: "impartially"

- **Where:** checklist, H2 row.
- **Options:** keep the draft without CENTCOM's word "impartially", or restore it.
- **Recommended:** none recorded.
- **Blocks:** the event-text freeze.

### A6. The second reader and the freeze

- **Where:** checklist, items 1–4 and "Freezing"; plan 3.7 and TM6.
- **Options:** who the second reader is, and when the file is frozen. Freezing is the
  owner's decision, made once every text is `checked` and A2–A5 are settled.
- **Recommended:** —.
- **Blocks:** stage 2; any holdout run. Every text is `not checked` and `frozen` is
  empty.

### A7. UANI method notes

- **Where:** `docs/research/uani-tanker-tracker-source-record.md`, "Method notes".
- **Options:**
  1. Read the method text from the archived tracker page through a filter that drops
     every line with a digit or a volume word. This needs the owner's explicit approval
     under TM6, since the page is a data view.
  2. Ask UANI for a methodology note.
  3. Record the method at stage 3. This would be a deviation from TM6.
- **Recommended:** not option 3. No choice is recorded between 1 and 2. Option 1 is "the
  only way found to record the method at stage 2". Option 2 depends on a reply.
- **Blocks:** 6(b) step 1; stage 2.

### A8. UANI vintage access route

- **Where:** UANI record, "Still to do".
- **Options:** Wayback copies, or a copy saved by the owner in a browser. Fixed before
  any run. The download date itself is set at stage 3.
- **Recommended:** none recorded.
- **Blocks:** 6(b) step 1; stage 3's download.

### A9. UANI licence judgment

- **Where:** UANI record, "What this means for the study".
- **Options:**
  - judge that using monthly figures for non-commercial research fits the terms;
  - ask UANI for written permission;
  - do not use the series. Then ME2's estimate-based crude secondary has no source.
- **Recommended:** asking UANI is "the safe route". Until then the record recommends
  keeping values outside git and out of exported packages, and reporting only derived
  scores with UANI cited.
- **Blocks:** 6(b) step 1; ME2's estimate-based crude secondary (ADR 0039's estimate
  case).

### A10. EIA SHIP Act report record

- **Where:** `docs/research/eia-ship-act-source-record.md` (November 10, 2026); UANI
  record, "Still to do".
- **Done.** The record holds:
  - the statute: P.L. 118-50, Division J, Sec. 4 (22 U.S.C. 8573), an annual EIA report
    with Iran's barrels exported per year, in total and to China;
  - the landing page and the three files' URLs, with their HEAD headers (size,
    Last-Modified, ETag) and the archive's capture history and content digests, so
    stage 3 can check the file it downloads. These dates are not publication dates;
    the 2025 file was online before its Last-Modified date and was later replaced;
  - EIA's reuse page (public domain, credit with the publication date; licensed
    material excepted).

  Raw copies are on the Mac and on Stetson, matched byte for byte. No edition of the
  report was opened.
- **Options (what is left):**
  - **Method notes.** No separate method page exists, so the method is in the
    reports. The record gives three options:
    1. read the 2024 file, whose bytes match the archive's capture of October 18,
       2024, so they predate the window;
    2. read the current edition through a digit and volume-word filter, with TM6
       approval;
    3. defer to stage 3, a deviation.
  - **Vortexa.** Whether the report marks its Vortexa-based tables as licensed
    material, checked when the report is opened.
  - **The unit rule.** The rule for converting the published annual figure into
    `--ship-act-2025-total`'s reference units, fixed before the runs.
- **Recommended:** options 1 and 2 for the method notes, both with the owner's
  approval. Option 3 is not recommended.
- **Blocks:** 6(b) step 1. `estimate_crude.py` also needs its 2025 total
  (`--ship-act-2025-total`) in the estimate case.

### A11. Conversion factors

- **Where:** `docs/research/conversion-factors-sources.md`, "Owner choices";
  `tradeflows/units.py` (`STATUS` = proposed); PR #71, merged as Proposed.
- **Options:**
  - **F1:** one world crude factor, or factors by origin;
  - **F2:** one gas factor for LNG and pipeline gas, or a separate pipeline-gas factor
    if one can be sourced;
  - **F4:** gas energy content: EI's 40 MJ/m³ gross, EIA's 1,036 Btu/cf, or CER's
    1,000 Btu/cf;
  - accept the record.
- **Recommended:** F1 7.32 bbl/t, one factor; F2 CER's 1,379.56 m³/t for both; F4 EI's
  40 MJ/m³ (37.912 million mmbtu per bcm).
- **Blocks:** stage 2 (plan 1.0); the real-unit engine's units and gas payments (ADR
  0041).

### A12. The known-events list

- **Where:** plan TM6 (stage 2) and 6(a) steps 1–6; 7.2, "The list is not frozen";
  Roadmap ("Freeze the known-events list": after the adapter probes and the second
  reader's check).
- **Options:**
  - freeze before any holdout run, as TM6 requires. This waits for the hand-graded
    adapter probes (6a step 1), and the adapters do not exist yet;
  - TM6's alternative: freeze after the runs but before any trace is opened, as 6(a)
    step 6 allows. Then no trace is opened, and the scoring vintage is not downloaded,
    until the list is committed.
- **Recommended:** TM6, before any run. The alternative is "acceptable if the probes
  delay the runs".
- **Blocks:** stage 2; the event pools of 1.1(e)–(g). The training-data scans behind it
  are done, with gaps stated in 7.2.

### A13. Anticipation labels

- **Where:** STATUS, November 8 ("Not done here"); event table, `anticipation`;
  `docs/research/probe-results/2026-11-05-advance-signals-2025-sources-us-china-iran.md`.
- **Options:**
  - **H2:** keep "surprise" (the table and the November 3 label), or "partly
    anticipated" (the November 5 suggestion, "borderline surprise"). Partly
    anticipated events are reported as anticipated (owner, November 3), so this moves
    H2 between groups. Its S8–H2 cluster is overlapping, so secondary only.
  - **Smaller "may prefer" notes** in the same file, none changing a group:
    - T6, T9 and H3: "surprise" suggested, the owner "may prefer" partly anticipated.
      Each is surprise in the table;
    - T7: anticipated suggested, the owner may keep "partly"; the table has partly;
    - S8: anticipated suggested, "borderline partly"; the table has partly.
- **Recommended:** H2: "partly anticipated" was suggested; nothing is decided. For the
  rest, the table follows the suggestions or the partly note.
- **Blocks:** the anticipated/surprise split (3.3 step 5; 7.2), fixed at stage 2.

### A14. The R7/R9 search-snippet exposure

- **Where:** `docs/research/r7-r9-short-term-share-search.md`, "How the search was
  done" and "For the owner" 3; STATUS, November 8.
- **What happened:** a subagent's search tool showed 2024 spot shares from 2025
  publications, and 2025–2026 statements on Russian LNG, in result summaries. They were
  not opened, recorded or used. The main session did not see them.
- **Options:** none are recorded. By analogy with A16:
  - (a) keep the record and take no other action;
  - (b) also flag RU→CN LNG and pipeline gas in the results as exposed;
  - (c) another rule.
- **Recommended:** none recorded.
- **Blocks:** stage 2's blinding statement (TM6).

### A15. GIIGNL's 2023 LNG share for R7 and R9

- **Where:** the R7/R9 search record, "For the owner" 2; Roadmap; ADR 0042, Decision 6.
- **Options:**
  - keep the rule as written. A stated 2024 share is required, so R7 and R9 stay text
    only inside the window;
  - accept a 2023 share computed from GIIGNL's June 2024 report (about 42% for the EU
    countries it lists). That changes the rule: R7's and R9's LNG phases would be
    enforced from April 2026 and would leave 1.1(g), and plan 2.7 would change.
- **Recommended:** none recorded. The record says the rule as written does not count
  it, and the Roadmap says "text only stands unless the owner accepts a 2023 share".
- **Blocks:** A1, if accepted (the R7/R9 rows of 2.7).

### A16. The PSD bulk-file download record

- **Where:** plan TM6, "TM6 record: a download while choosing sources, November 5,
  2026"; `docs/research/m6-four-commodity-sources.md`, "Blindness".
- **Options:**
  - (a) keep the record and read stage 2 as "no by-origin value … has been read";
  - (b) also flag US→CN wheat in the results as exposed;
  - (c) another rule.
- **Recommended:** none recorded.
- **Blocks:** stage 2's statement that no by-origin test value was downloaded.

### A17. Empty simulated import

- **Where:** `holdout_scoring/README.md`, reading 1 and "Not built"; STATUS, November 5
  and 9.
- **What happens now:** a run that imports nothing into China in a scored
  commodity-month has no share. Every comparison touching that cell is reported "not
  computed".
- **Options:**
  - drop the cell from every side and run;
  - give the empty run all-zero shares.

  Re-freeze 1's RF1, the consumable stock reset to zero in re-anchored mode, removed
  the main cause in C1/C2's mode, but not the case itself.
- **Recommended:** none recorded.
- **Note:** the README asks for the rule "before stage 1 closes". Stage 1 closed
  November 5, so the rule would now be a dated clarification of C1/C2's computation.
  It is not a new measure.
- **Blocks:** C1 and C2, whenever a run imports nothing in a scored cell.

### A18. `holdout_scoring` readings 2–15

- **Where:** `holdout_scoring/README.md`, "Readings this package had to make". On
  November 5 STATUS counted "ten more readings" (then 2–11). Readings 12–15 were added
  since.
- **Options:** confirm each reading, or change it:
  - 2: 1.4(b) withholds C2's claim;
  - 3: between-run SD with ddof 1;
  - 4: the sign condition on point differences, with a zero failing it;
  - 5: percentile intervals;
  - 6: versions bootstrapped separately with the same seed;
  - 7: C1 cells without a comparator share leave C1 only;
  - 8: undeclared missing references are an error;
  - 9: the merged link's exclusions;
  - 10: log score clipping at [0.01, 0.99];
  - 11: ME8's "rule after window start" pool;
  - 12: seasonal needs `R(t−12)`;
  - 13: TM2's rule keeps R9 available. The alternative is TM2's effects list, which
    makes R9 unavailable by listing `R9-RUCN-pipe` in `unavailable_clusters`;
  - 14: ME2's estimate-based range;
  - 15: the two-month comparison for every condition and mode.
- **Recommended:** the readings as written. The scorer follows the rule in 13.
- **Blocks:** C1, C2 and the secondaries as computed. Reading 13 decides whether one
  clean cluster (R9 on pipeline gas) is scored.

### A19. T6's MOF notices: event-table notes and T5's suspension

- **Where:** `docs/research/stage2-engine-column-check.md`, "N5: China's November 2025
  notices" (November 10, 2026); `tradeflows/holdout_events.json` (T1, T5 and T6
  notes); ADR 0042, Decision 5.
- **Found:** T6's notices (2025 No. 9 and No. 10, in force from 13:01, November 10,
  2025) change only soybeans and wheat, so the rule table needs no T6 rows beyond them.
  T1's added rates on crude and LNG stay in force. No. 4's added rate on all US goods is
  10%, with 24% suspended, from 12:01, May 14, 2025 (No. 7) through the window (No. 8,
  then No. 10).
- **Options:**
  - **The three event-table notes.** Close each from the notices, or leave it open:
    - T1: "not confirmed" whether its rates still apply. They apply.
    - T5: the August extension "was not verified". It is No. 8.
    - T6: the effective dates are "not given". Both are 13:01, November 10, 2025.
  - **T5's suspension in the rule table**, which must not lapse after No. 7's 90 days:
    - **(a)** give T5's rows no end date in the window, citing No. 8 and No. 10;
    - **(b)** end T5's suspension after 90 days, and add T6 rows (and No. 8 rows)
      for crude, LNG and pipeline gas that renew it with no change in rate.
- **Recommended:** close the three notes; (a), which is simpler and gives the same
  rates.
- **Blocks:** the event table's notes (the stage-2 event freeze); the rule table's
  tariff rates (ADR 0042 Decision 5), so the runs.

## B. The holdout runs' inputs and models

These are not stage-2 items in TM6's list, but no holdout run can start without them.

### B1. Trade-table flags (PR #66) and missing cells

- **Where:** `docs/research/m6-four-commodity-sources.md`, "Flags for the owner" and
  "Next steps"; STATUS, "Four-commodity trade tables"; Roadmap.
- **Options**, each with a proposal in the sources record. The rows stay as they are
  until decided:
  - Iran's LNG exports: replace them with the partner mirror in every year;
  - Iran's pipeline-gas imports: use OPEC's bulletin in every year;
  - Iran's 2018 pipeline-gas exports (40 t against 12.3 bcm);
  - Russia's pipeline gas 2010–2015: use the bulletin for those years too;
  - PSD months to December 2024 from a 2024/25 marketing year (44 rows): options are on
    the rows;
  - China's wheat from 2025, "wheat and wheat flour": adjust or not. No flour factor is
    applied.

  The Roadmap adds the 14 cells still missing to 2024.
- **Recommended:** the proposal under each flag.
- **Blocks:** the engine's input series (ADR 0043: supply and need from lagged real
  totals); the warm-up and development windows.

### B2. Russia's and Iran's 2025–2026 energy trade

- **Where:** m6 sources record, "Next steps"; STATUS, "Missing from 2025" (300 of 800
  cells).
- **Options:** labeled unofficial sources (tanker tracking, company reports), or
  another route. OPEC's 2026 bulletin covers 2025 but holds crude exports by
  destination, so it waits for stage 3 (TM6).
- **Recommended:** none recorded. The record says the candidates "would need labels
  and an owner decision".
- **Blocks:** Russia's and Iran's supply and need in every holdout round (ADR 0043).

### B3. Training recipe and the Q&A system turn

- **Where:** STATUS, "Training recipe trial (Milestone 7)"; Roadmap.
- **Options:**
  - the recipe from the November 5–6 trial. Rank 64 at 4e-4 had the lowest loss after
    two passes, on one seed, and the record calls the gaps small;
  - what the Q&A examples' system turn holds (`corpus.qa_system_prompt`).
- **Recommended:** none ("No recipe is chosen; the owner chooses").
- **Blocks:** the country adapters, and so the country condition's runs and the
  hand-graded adapter probes behind A12.
- **Decided (owner, November 10, 2026), for the first training run:** LoRA rank 64
  (alpha 128), learning rate 4e-4, two passes, stage 1 (continued pretraining) only.
  No real Q&A pairs exist (only China's briefings are Q&A, and ADR 0031 rules out
  gpt-6-luna answers), so the run has no Q&A stage and the system-turn choice waits
  until one is added. The configs are `training/configs/m7-run1-<country>.toml`; they
  validate on each corpus's own 10% holdout from phase1-v6, and the final adapter is
  the one used.

### B4. Neutral corpus

- **Where:** STATUS, "Corpus review fixes, phase1-v6"; Roadmap.
- **Options:** match the country corpora's topic shares, or only their topic tags (as
  now).
- **Recommended:** none recorded.
- **Blocks:** the neutral adapter, and so the neutral condition's runs (C2).

## C. Also blocking the runs, but not owner choices

Listed so they are not mistaken for open decisions. State of `master` at `0c90afe`
(PRs #74–#79), from `STATUS.md`:

- **The engine.**
  - **Built:** configuration version 11 (PR #74) builds ADR 0041: real units, the
    price band, F2 forecasts and P2 payoffs. It is engine-only, and no model has run
    it.
  - **Built:** `tradeflows/world_inputs.py` (Milestone 6 PR 2, #79) builds the
    world-inputs file for the development window. Nothing in the engine reads it
    yet, and no holdout file was built.
  - **Still to build:**
    - ADR 0042's world market (Milestone 6 PR 3) and its rule table (Decision 5:
      tariff rates, `g_k`);
    - ADR 0043–0045's real series, storage and event texts in the engine (PRs 4–5);
    - the world-inputs loader, replay views and holdout guard that let the dashboard
      and CLI offer version 11 (PR 6).
- **Sources still to find:**
  - Russia's crude discount `δ`, and a page supporting Iran's closed crude row to `W`
    (both ADR 0042);
  - the band width's pre-May-2022 source (ADR 0041);
  - storage figures (ADR 0045, `docs/research/m6-storage-capacity-sources.md`);
  - a vintage source or seasonal profile for the totals the world inputs spread
    evenly (ADR 0043).
- **TM1's other 2026 texts:** prompts, observation templates, rule and friction text,
  and adapter recipes. Not written yet.
- **In `holdout_scoring`:**
  - **Built**, on synthetic data:
    - 1.1(e)'s response statistic and σ_L, and 1.1(f) (`responses.py`, PR #76);
    - 1.1(g)'s compliance change and rerouting, with R7's and R9's LNG phases merged
      per link (`sanctions.py`, PR #76);
    - the rest of re-freeze 1's list (PR #78).
  - **Still unbuilt:**
    - the trace exporter, and every extract these measures read: flows with market
      sales, offers' new columns, slots, menus, round-end, refusals, statements,
      actions, the access table, sell amounts and smallest steps. They wait on the
      real-data engine;
    - the swap replay, which needs the adapters;
    - the random baseline's 100 runs, which need the engine;
    - 1.6's historical-analogy baseline.
  - **Inputs not yet written:** `sanctions.csv`, which restates plan 2.7 per link
    with R7's and R9's dates (R9's pipeline gas is 2026-06-17), and the other scorer
    inputs. They are written when the scorer is run.
- **The rule table's check of T6's rows (engine-column check, N5).** Done November 10,
  2026: T6 changes only soybeans and wheat. The owner choices it raised are **A19**.
