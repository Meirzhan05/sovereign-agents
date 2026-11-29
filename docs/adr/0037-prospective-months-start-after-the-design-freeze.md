# Prospective months start after the measure freeze, take events by a fixed rule, and stay secondary

**Date:** November 3, 2026; revised November 3 and November 4 after two
independent reviews.
**Status:** Rejected (owner decision, November 5, 2026). The owner dropped the
prospective window altogether: this is a one-semester project, and waiting for
months to happen and for China's data on them is not practical within it. The
study is scored on the retrospective test window (January 2025 – August 2026)
only. Holdout plan Sections 4.1, 4.2 and 7 (TM4, TM5, TM7, SS2) record the
change. The proposal below is kept as written, as the record of what was
considered. Numbered 0037 because 0035 and 0036 are taken on unmerged
branches.

The holdout plan scores "October 2026 onward" as the prospective window, and
gives the reason that those months "were unknown to both the models and the
researcher when this plan was fixed". That reason no longer holds:
- the plan is not frozen yet;
- October 2026 has passed, so its events were known when the remaining test
  design was written;
- 1.0 "Preconditions" lets the measures be revised and frozen again after the
  the real-data world ADRs, which come after the test design.

The plan also leaves three gaps for later months:
- it has no rule for which events are shown or scored; the shortlist ends with
  R11 and H4 in July 2026;
- it does not say which conditions, modes and runs continue;
- 1.1(e) and (f) cut every window at August 2026, so read literally no
  prospective cluster could be scored.

## Decision

1. **Measure freeze.** The measure freeze is the later of:
   - the owner's acceptance of the test design (the plan's stage-1 freeze,
     Section 7, TM6);
   - the last re-freeze of the measures under 1.0 "Preconditions".

   No measure revision may cite, or be checked against, an outcome from a
   month after August 2026. The confirmatory tests keep their stage-1
   definitions whatever a re-freeze does (ADR 0038, item 1).
2. **Start.** The prospective window starts with the first calendar month that
   begins after the measure freeze. Months from September 2026 until then are
   buffer: simulated, never scored.
3. **Restart.** If a measure is revised after the window has started, the
   window starts again after the new freeze. The earlier months are reported
   separately as "before revision" and do not count toward the checkpoints.
4. **Events.** An event in a prospective or buffer month is **included** if it
   is one of these kinds, on an official page of the listed sources. Included
   means its text reaches the models; in a prospective month it is also
   scored.
   - a change in a US or Chinese tariff covering crude, gas, soybeans or wheat
     (White House presidential actions; China's Tariff Commission notices);
   - an OFAC designation of a refinery, terminal or trader in China for
     Iranian or Russian oil (OFAC recent actions);
   - an EU or UK sanctions package, price-cap change or import ban on Russian
     crude or gas (European Commission and gov.uk pages);
   - an OPEC+ production decision, as reported by EIA;
   - a statement by EIA, the White House or UN News that the Strait of Hormuz
     was closed to shipping or reopened, or that a blockade of it began or
     ended;
   - a UN Security Council sanctions decision on Iran.

   How each included event is handled:
   - **Dates** (ADR 0036):
     - `t_e` is the month of the date the page gives for the decision, the
       closure or the blockade itself, never the month of the page.
     - `information_month` is the publication month of the earliest
       qualifying page; an EIA STEO counts in its publication month.
     - `rule_month` follows ADR 0036. If it would come before the text, the
       rule binds from `information_month`.
     - A cluster whose post-window starts before its text arrives is labeled
       "text after window start" (plan Section 7, ME8).
   - **Rules.** Its links and expected direction follow the plan's mechanism
     rule (1.0), its clusters the cluster rule (1.0), and its text plan
     Section 3.7.
   - **Deadline.** A month's event list, with texts, links and directions, is
     committed before China's final by-origin bulletin for that month.
   - **Late events.** An event whose qualifying page appears after that
     deadline is labeled **late**. Its text reaches the models from the next
     round as context, and it is never scored.
   - **Buffer months.** For buffer months already past at the stage-1 freeze,
     the list is fixed at that freeze. Buffer events are never scored. A
     prospective cluster with a buffer event on the same link in its
     pre-window is overlapping (1.0).
5. **Labels.** A prospective round whose trace hash is committed before China's
   final bulletin for that month is **recorded ahead**. Other prospective
   rounds are **post-freeze**. Both are scored with the measures as frozen;
   recorded-ahead rounds are also reported as their own subset.
6. **Runs and windows.**
   - **Runs.**
     - All four conditions continue in both modes, five runs each, with the
       same seeds, adapters and configuration.
     - The random baseline continues with its 100 seeds.
     - The swap panel and the 16 assignments do not continue.
     - If capacity is short, the country and neutral adapters in re-anchored
       mode run first.
     - Each `gpt-6-luna` month needs the owner's explicit start.
   - **Window cut.** For a prospective cluster, 1.1(e)'s cut and 1.1(f)'s
     censoring fall at the last month with final data in that checkpoint's
     vintage, not at August 2026.
     - A cluster with fewer than two post-window months by then is scored at
       a later checkpoint.
     - Retrospective clusters keep the August 2026 cut.
   - **Vintages.** Each checkpoint takes its own vintage, which retrospective
     scores never use.
7. **Checkpoints, all secondary.** Prospective results are secondary at every
   checkpoint and never confirmatory, so the study's confirmatory tests stay
   the two of ADR 0038.
   - After six prospective months with final data in a vintage, a descriptive
     report.
   - From 12 such months, C1 and C2 are also computed on prospective months,
     as secondary comparisons. They use ADR 0038's bootstrap with 95%
     intervals.

   Prospective scoring is not a gate for the holdout test design or for the retrospective
   holdout result.
8. **`gpt-6-luna`.** Its prospective rounds are described as leakage-free only
   if its model identifier is a fixed snapshot, recorded at the measure freeze
   and used unchanged. Otherwise each round records the identifier and the
   provider's response metadata, and the report says the model may have
   changed.

## Reasons

- **Why wait for the last revision.** Prospective months are clean only if the
  measures and the event rule were fixed before anything in them was known.
  Because 1.0 allows a revision after the test design is accepted, that holds
  only after the last revision. A rule that revisions use no prospective
  outcomes could not be checked by anyone else.
- **A written rule** makes event choice mechanical. Choosing events after
  seeing a month would be the design leak the window is meant to avoid.
- **No outcome triggers.** A trigger such as "Hormuz flows changed by at
  least 1 million b/d", in the first revision, selects events on the outcome
  being scored. Dated by EIA's statement, it would also put the shock inside
  the pre-window.
  - Closures, reopenings and blockades have their own dates.
  - Dating each event from the page's own account of it keeps the pre-window
    before the event.
- **The deadline** keeps a month's events fixed before its flows by origin
  appear.
  - China's preliminary totals may be out by then, but they give no split by
    origin, and links and directions follow from the event kind.
  - An earlier deadline, at the preliminary release, would make many OPEC+
    decisions late, because EIA often reports them in the next month's STEO.
- **A hash committed before the data** is the only evidence, visible to
  others, that the simulated month came first.
  - The adapters may not exist for the first prospective months,
    so those can only be post-freeze.
  - They stay free of design leak as long as nothing is tuned on them (plan
    Section 7, TM1).
- **Buffer months.** The free run simulates every buffer month, so buffer
  months need events by the same rule even though they are never scored.
- **The window cut.** The August 2026 cut marks the end of the available data.
  In prospective months that end moves.
- **Running every condition** keeps the prospective test the same design as
  the retrospective one.
- **Why prospective results stay secondary.** Making them confirmatory would
  need four tests. That weakens the two retrospective tests for tests that may
  never run, because the window may not reach 12 months within the project.
- **`gpt-6-luna`.** Prospective months are the only months that can be
  leakage-free for it, because its training data and cutoff are not public.
  That holds only if the model it answers with is fixed.

## Alternatives

- **October 2026, as written.** Rejected: its events were known when the
  design was written.
- **Start after the stage-1 freeze, and forbid revisions from using
  prospective outcomes.** Rejected: no one else can check that a revision did
  not use them.
- **Score September and October 2026 now that their data exist.** Rejected:
  it reopens the cluster windows (plan 2.8, cut at August 2026) after more
  outcomes are known.
- **A Hormuz flow-change trigger**, or `t_e` at the page's month. Rejected for
  the reasons above.
- **The literal August 2026 cut.** Rejected: no prospective cluster could be
  scored.
- **The country and neutral adapters only.** Cheaper; kept as the priority
  when capacity is short.
- **Prospective C1 and C2 as confirmatory, with Bonferroni over four.**
  Rejected for the reason above.
- **Drop prospective scoring.** The owner set "predict now, check later"
  testing aside on October 19, 2026 as impractical within a semester. That was
  said in conversation and is not recorded in an ADR. The plan of October 26
  kept a prospective window. This ADR keeps it secondary, so dropping it later
  changes no other result.
- **Events chosen by the owner's judgment each month.** Rejected: a choice
  made after the fact.
- **No events in buffer months.** Rejected: the simulated world would miss
  known events before the first prospective clusters.

## Consequences

- Plan 4.1's "Prospective: October 2026 onward" and the 4.2 paragraph on
  prospective months are replaced by this rule. The buffer row covers
  September 2026 to the month before the prospective start.
- The start depends on when the real-data world ADRs are accepted and is likely
  to be months after the stage-1 freeze.
- Each prospective and buffer month needs a small, fixed piece of work: check
  the listed sources, then write and commit the event texts. Once the system
  exists, the rounds are also run and hashed before the bulletin.
- The runs continue the free-running and re-anchored holdout runs. A change to
  the adapters or configuration starts a new run, which is labeled and kept.
- China's bulletin day is known for one month only (August 2026, posted
  September 18) and is checked as each month arrives.
