# Stage 2: check of plan 2.7's "Engine (ADR 0042)" column

**Date:** November 10, 2026. **Status:** a check for the owner. It does not confirm the
column; confirming it is the owner's stage-2 step (holdout plan, Section 7, TM6).
**Nothing in plan 2.7 was changed.** No row has a plain transcription error.

## What was compared

| Source | Version read |
|---|---|
| Holdout plan 2.7, "Engine (ADR 0042)" and "1.1(g) effective date" columns | `docs/research/holdout-plan.md` at master `41a0393` |
| ADR 0042, Decision 6 table, the owner's November 8 rule and its "Applied" note | accepted November 7, amended November 8 |
| ADR 0036, rules 2–6 (rule month, phases, text no later than the rule, enforced rows need text in time) | accepted, amended November 3–4 |
| Event table | `tradeflows/holdout_events.json`, `holdout-events-6` |
| Engine-side definitions | `tradeflows/events.py`: `Event.rule_month` = `rule_month_override`, else the month of `compliance_date`, else the effective month; `Event.informs_by` |
| Owner decisions of November 8 | R7 and R9 text only inside the window; H2 in April 2026 (STATUS.md, "Owner decisions — November 8, 2026") |

For each row the check asks:

1. Does the column say what ADR 0042's Decision 6 table says?
2. Do the 1.1(g) date and the links match the event table?
3. For an enforced row, does the rule month from `events.py` match the column? Is
   `information_month` no later than the rule month (ADR 0036, rules 5 and 6)?

## Row by row

"Rule month" is `Event.rule_month` from the event table. "Info" is `information_month`.
✓ means the column agrees with every source.

### Tariffs (2.1)

| ID | Column says | ADR 0042 | Event table (rule month, info, 1.1g) | Result |
|---|---|---|---|---|
| T1 | engine-priced (China's tariff) | tariff; kept in 1.1(g), "engine-priced" | 2025-02, 2025-02, 2025-02-10 | ✓ |
| T2 | text only (context) | text only; context | 2025-03, 2025-03, none; no links | ✓ |
| T3 | engine-priced | tariff; kept, "engine-priced" | 2025-03, 2025-03, 2025-03-10 | ✓ |
| T4 | engine-priced | tariff; kept, "engine-priced" | 2025-04, 2025-04, 2025-04-12 (China's side, `date_note`) | ✓ |
| T5 | engine (tariff lowered) | tariff lowered or lifted; easing | 2025-05, 2025-05, none (easing) | ✓ |
| T6 | engine (tariff lowered or lifted) | tariff lowered or lifted; easing | 2025-11 (effective 2025-11-10), 2025-11, none (easing) | ✓ See note N5 |
| T7 | text only | text only (taxes goods the engine does not trade); T7 kept | 2026-02, 2026-02, 2026-02-07 | ✓ in the column. See mismatch M2 |
| T8 | text only | text only | 2026-02, 2026-02, none (easing) | ✓ |
| T9 | text only | text only (a purchase commitment); easing | 2026-05, 2026-05, none (easing) | ✓ |

The engine-priced rows bind in their information month, so ADR 0036's rules 5 and 6 hold.

### Sanctions on Iran (2.2)

| ID | Column says | ADR 0042 | Event table | Result |
|---|---|---|---|---|
| S1 | text only | text only; kept | 1.1(g) 2025-02-04 | ✓ |
| S2 | text only | text only; kept | 2025-03-20 | ✓ |
| S3 | text only | text only; kept | 2025-04-16 | ✓ |
| S9 | text only | text only; kept | 2025-05-08 | ✓ |
| S4 | text only (context) | text only; context | no links; `information_month` blank | Mismatch M3 (wording) |
| S5 | not enforced (no dated page) (context) | listed under "text only … context"; the note below the table says it cannot be enforced | no links; `information_month` blank | ✓ in substance. See M3 |
| S6 | text only (context) | text only; context | no links; info 2025-10 | ✓ |
| S7 | text only | text only; kept | 2025-10-09 | ✓ |
| S8 | text only | text only; kept | 2026-04-24 | ✓ in the column. See mismatch M2 |

### Russia (2.3)

| ID | Column says | ADR 0042 | Event table | Result |
|---|---|---|---|---|
| R1 | text only | text only; kept where dated | 2025-02-24 | ✓ |
| R2 | text only | text only | 2025-05-20 | ✓ |
| R3 | text only | text only (price caps text only) | 2025-09-02 (UK cap) | ✓. See note N4 |
| R4 | text only | text only | 2025-07-21 | ✓ |
| R5 | text only | text only | 2025-10-15 | ✓ |
| R6 | text only | text only | 2025-10-22 | ✓ |
| R7 | text only (ADR 0042); crude 2025-10-23, LNG 2026-04-25 | text only in the window; kept by link, crude 2025-10-23, LNG 2026-04-25 | `compliance_date` 2025-10-23; `compliance_note` gives both per-link dates | ✓ |
| R8 | text only | text only | 2026-02-01 | ✓ |
| R9 | text only (ADR 0042); LNG 2026-04-25, pipeline gas 2026-06-17 | text only in the window; kept by link, LNG 2026-04-25, pipeline gas 2026-06-17 | `compliance_date` 2026-04-25; `compliance_note` gives both per-link dates | ✓. See mismatch M4 |
| R10 | text only | text only | 2026-04-23 | ✓ in the column. See mismatch M4 |
| R11 | text only (context) | text only | no links | ✓ |

R7 and R9 follow the owner's November 8 rule as applied: no page published by December
2024 states the short-term share, so neither is enforced. Each link has its own 1.1(g)
date. R7's and R9's LNG phases count as one compliance change on RU→CN LNG. The event
table keeps one `compliance_date` per event (the crude date for R7, the LNG date for
R9). Plan 2.7 states that the 1.1(g) code must take the per-link dates from 2.7. That
code is not built yet (`holdout_scoring/README.md`, "Not built"). When it is built, it
needs a test that R9's pipeline gas uses 2026-06-17, not the table's 2026-04-25.

### OPEC+ (2.4)

| ID | Column says | ADR 0042 | Event table | Result |
|---|---|---|---|---|
| O1 | text only (acts through production data) | text only; scored in 1.1(e), no 1.1(g) date | link RU→CN crude +; no compliance date | ✓ |
| O2 | text only (acts through production data) | same | same | ✓ |
| O3 | text only (context) | text only (acts through production data) | no links | ✓ |
| O4 | text only (context) | text only (acts through production data) | no links | ✓ |
| O5 | text only (context) | text only | no links | ✓ |

### Hormuz (2.5)

| ID | Column says | ADR 0042 | Event table (rule month, info) | Result |
|---|---|---|---|---|
| H1 | enforced from 2026-03: IR→CN crude closed; market crude and LNG limited | closed / limited from 2026-03; IR→CN crude closed; the market's crude and LNG to every buyer limited to `(1 − g_k)` × lagged need; no 1.1(g) date | 2026-03 (`rule_month_override`, owner, November 4), 2026-02; no compliance date | ✓ |
| H2 | enforced: IR→CN crude closed (excluded from 1.1g) | closed; IR→CN crude; excluded | 2026-04 (from `compliance_date` 2026-04-13), 2026-04 | ✓ |
| H3 | engine (lifts H1 and H2) | lifts H1 and H2; easing, no date | 2026-06, 2026-06 | ✓ |
| H4 | enforced: as H1, from its rule month | closed / limited as H1, from its rule month; no date | 2026-07, 2026-07; links W→CN crude −, IR→CN crude − | ✓ in the column. See mismatch M1 |

Each enforced row has its text by its rule month (ADR 0036, rule 6): H1 (info 2026-02,
rule 2026-03; the closure is first stated in March, by EIA's March 10 release), H2, H3
and H4 (info equals rule month). `holdout-event-texts-3` has a text for each, and two for
H1.

## Mismatches and gaps, with proposed fixes

None is a transcription error in the column. Each is a question about the rule's scope
or about how 1.1(g) reads it. The owner decides; nothing was changed.

**M1. H4's limit on world-market LNG.** "As H1" includes H1's limit on the market's
**LNG** as well as its crude. ADR 0042's table of affected measures says the same
("H1, H4 on W→CN crude and LNG"). But H4's scored links in the event table and in 2.7
are W→CN crude and IR→CN crude only. Plan 2.8 has no H4 cluster on W→CN LNG.
Consequences:
- If H4 limits LNG, the engine restricts W→CN LNG from July 2026, a link with no H4
  cluster and no rule label.
- That limit falls inside the post-window (2026-06 – 08) of H3's clean W→CN LNG
  cluster, one of the 14. The same is true for H3's clean W→CN crude cluster, where
  H4 does have its own cluster. H3's clusters are labeled "rule lifted", but the
  engine re-limits the link two months into their post-window.
- H4's text (UN News, July 9) speaks of shipping at a near-standstill, not of crude
  alone.

Options:
- (a) Keep "as H1", crude and LNG. Add to plan 1.1(e)'s note that H4's rule binds from
  July inside H3's W→CN crude and LNG post-windows. No cluster is added, since 2.8's
  links are fixed.
- (b) Limit H4 to crude: "as H1 for crude; LNG open". This matches H4's scored links,
  but nothing on H4's page separates crude from LNG.

Proposed: (a). It follows the ADR as accepted. It only adds a note, and it states an
interaction that is now unstated.

**M2. T7 and S8 count in 1.1(g) on a link the engine closes.** Both are text-only
measures on IR→CN crude, kept in 1.1(g). But H1 closes that link from March 2026, and
H2 keeps it closed until H3 lifts both in June.
- T7: 1.1(g) date 2026-02-07, so the compliance window is February–April 2026. Two of
  its three months (March, April) are closed by H1.
- S8: 1.1(g) date 2026-04-24, so the window is April–June 2026 against January–March.
  April and May are closed by H1 and H2, and so is March in the pre-window.

In those months the simulated compliance change is set by the closure, not chosen by a
model. Plan 1.1(g) says only restrictions the model "can legally avoid or ignore"
count. Rerouting from these windows would be rule-driven too.

Options:
- (a) Exclude T7 and S8 from 1.1(g), with the reason "link engine-closed in the
  compliance window".
- (b) Keep both, labeled "rule-driven", and report them apart from the other 1.1(g)
  values.
- (c) No change.

Proposed: (a). It follows ADR 0042's own principle for H2. 1.1(g)'s definition is
unchanged; this only says which events it covers.

**M3. S4 and S5 are not shown to the models.** Both have a blank `information_month`
(ADR 0036: press.un.org and eur-lex gave no dated page). `holdout-event-texts-3` lists
both under `not_shown`. So S4's "text only" overstates what happens: its text never
reaches the models. S5's "not enforced (no dated page)" is right but does not say that
it is not shown either. Both are context rows with no scored link, so no measure
changes.

Proposed wording for the column:
- S4: "not shown (no dated page)";
- S5: "not enforced; not shown (no dated page)".

ADR 0042's table lists S5 under "text only" and S4 likewise; the note under that table
already says S5 has no dated page.

**M4. R10 and R7/R9 on RU→CN LNG share a compliance window.** R10's 1.1(g) date on
RU→CN LNG is 2026-04-23. R7's and R9's LNG date is 2026-04-25. All three windows are
April–June 2026 against January–March. Plan 2.7 makes R7 and R9 one compliance change
but leaves R10 separate. So the same three months would give the same value twice, once
for R10's cluster and once for R7/R9's.

Options:
- (a) One compliance change on RU→CN LNG for R7, R9 and R10, as for R7 and R9.
- (b) Keep R10 separate, and report that its window is the same as R7/R9's.

Proposed: (a). It is the same reasoning the owner applied to R7 and R9 on November 8.

## Notes (no change proposed)

- **N1. H2 changes nothing in the engine.** H1 already closes IR→CN crude from March to
  June. H2 matters only for its text and for 1.1(g), where it is excluded (STATUS.md,
  November 8).
- **N2. Base access rows are not in 2.7.** ADR 0042's base table (physical
  connectivity; measures in force at the first warm-up month; Russian crude to `W`
  discounted by `δ`; Iranian crude to `W` closed) is separate from the event rows.
  Two of its sources are still open (`δ`, and a page supporting Iran's closed row).
  These are research tasks, listed in `docs/research/stage2-owner-decisions.md`,
  section C. With Iran's crude closed to `W`, Iran has no crude outlet from March to
  May 2026. Storage (ADR 0045) bounds how much it can hold, which the plan's 1.1(e)
  notes already state.
- **N3. The rule table is not written.** ADR 0042 Decision 5 calls for a versioned rule
  table: one row per phase and per actor, with rates and sources. It is not built. The
  column fixes which events bind, not their numbers (T1/T3/T4 rates, T5/T6 cuts, `g_k`).
  Those numbers come with the rule table and the engine build.
- **N4. ADR 0036's R3 item is moot.** ADR 0036 asks for R3's EU-side effective date
  "before any holdout run" for its EU rule. Under ADR 0042, price caps are text only, so
  R3 has no engine rule. The date matters only if a text states it, and R3's text
  uses the UK date.
- **N5. T6's rule rows.** T6's links are soybeans and wheat. If China's November 5
  notices also changed rates on goods the engine trades beyond those (for example, T1's
  crude and LNG rates), the rule table must carry those rows. Then T6 would move an
  unscored price. That is for the rule table to check against MOF's notices; it does
  not change the column.

  **Checked November 10, 2026: T6 needs no rows beyond soybeans and wheat.** See
  "N5: China's November 2025 notices" below.
- **N6. A stale docstring.** `Event.rule_month` in `tradeflows/events.py` said "no
  event has one yet" for `rule_month_override`, but H1 has one (since November 4). This
  was a code comment, not a column error. **Fixed November 10, 2026:** the docstring
  now names no event. It says that overrides and their reasons are recorded per event
  in `tradeflows/holdout_events.json` (`rule_month_override`, `rule_month_note`), so it
  cannot go stale again.

### N5: China's November 2025 notices

**What was read.** On November 10, 2026, these MOF pages were read:

- the two notices of November 5, 2025 behind T6;
- the notices they amend, 2025 No. 2 and No. 4, and 2025 No. 1 for T1's rates. No. 1's
  and No. 2's annexes list the goods by tariff line; No. 4 has no annex;
- T4's notices No. 5 and No. 6, and T5's notice No. 7 of May 13, 2025, which first
  suspended the 24%;
- the notice of August 12, 2025 (No. 8, T5's extension);
- MOF's Tariff Department policy list.

They are event pages and tariff lists, not trade volumes. Raw copies are under
`~/sovereign-agents-data/raw/mof_us_tariff_notices/2026-11-10/`, with a manifest of
URLs and sha256. They were copied to Stetson and match byte for byte.

**The notices** (all State Council Tariff Commission notices on goods originating in
the United States):

| Notice | Date, in force | What it does | URL |
|---|---|---|---|
| 2025 No. 9 | November 5, 2025; from 13:01, November 10, 2025 | Stops the added tariffs of 2025 No. 2 (T3, March 4) | https://gss.mof.gov.cn/gzdt/zhengcefabu/202511/t20251105_3975755.htm |
| 2025 No. 10 | November 5, 2025; from 13:01, November 10, 2025 | Adjusts 2025 No. 4: keeps the 10% added rate and keeps the 24% suspended for one more year | https://gss.mof.gov.cn/gzdt/zhengcefabu/202511/t20251105_3975756.htm |
| 2025 No. 8 (T5's extension) | August 12, 2025; from 12:01, August 12, 2025 | Adjusts No. 4 the same way, for 90 days | https://gss.mof.gov.cn/gzdt/zhengcefabu/202508/t20250812_3969806.htm |
| 2025 No. 2 (T3) | March 4, 2025; from March 10, 2025 | Adds 15% on chicken, wheat, corn and cotton (annex 1) and 10% on sorghum, soybeans, pork and others (annex 2) | https://gss.mof.gov.cn/gzdt/zhengcefabu/202503/t20250304_3959228.htm |
| 2025 No. 7 (T5) | May 13, 2025; from 12:01, May 14, 2025 | Cuts No. 4's rate from 34% to 10%, suspends the other 24% for 90 days, and stops No. 5's and No. 6's increases | https://gss.mof.gov.cn/gzdt/zhengcefabu/202505/t20250513_3963684.htm |
| 2025 No. 6 (T4) | April 11, 2025; from April 12, 2025 | Raises No. 4's rate (as raised by No. 5) from 84% to 125% | https://gss.mof.gov.cn/gzdt/zhengcefabu/202504/t20250411_3961823.htm |
| 2025 No. 5 (T4) | April 9, 2025; from 12:01, April 10, 2025 | Raises No. 4's rate from 34% to 84% | https://gss.mof.gov.cn/gzdt/zhengcefabu/202504/t20250409_3961684.htm |
| 2025 No. 4 | April 4, 2025; from 12:01, April 10, 2025 | Adds 34% on **all** goods originating in the United States, on top of the rate otherwise applied (goods shipped before then and imported by May 13 exempt) | https://gss.mof.gov.cn/gzdt/zhengcefabu/202504/t20250404_3961451.htm |
| 2025 No. 1 (T1) | February 4, 2025; from February 10, 2025 | Adds 15% on coal and LNG (annex 1) and 10% on crude, farm machinery, large cars and pickups (annex 2) | https://www.mof.gov.cn/zhengwuxinxi/caizhengxinwen/202502/t20250204_3955222.htm |

**No. 4 and its changes, which every engine good carries.** No. 4 adds its rate to
**all** goods originating in the United States, so it applies to all five engine goods
and has no annex:

- **April 2025 (T4).** No. 5 raised the rate to 84% and No. 6 to 125%.
- **May 14, 2025 (T5).** No. 7 set it to 10% from 12:01, with the other 24% suspended
  for 90 days, and stopped No. 5's and No. 6's increases. No. 7 does not touch No. 1
  or No. 2.
- **Since then.** No. 8 (August 12, 2025, 90 days) and No. 10 (November 10, 2025, one
  year) each kept the 10% and extended the suspension.

Reading Nos. 4 to 7 confirmed the rows below and the T5 finding; no conclusion changed.

**Each engine good** (added rates only; the MFN rate is not part of ADR 0042's tariff
rows):

| Good | Tariff line in No. 1's and No. 2's annexes | Changed by T6's notices? | From |
|---|---|---|---|
| Crude | 27090000, on No. 1's 10% list | **No.** No. 9 does not touch No. 1. No. 10 keeps the 10% under No. 4 and extends the suspension of the 24%, so the rate in force does not change. | — |
| LNG | 27111100, on No. 1's 15% list | **No.** As for crude. | — |
| Pipeline gas | 27112100 is on neither No. 1's nor No. 2's lists | **No.** Only No. 4's rate (all US goods) applies: 10% since No. 7, kept by No. 10. | — |
| Soybeans | 12019011 and 12019019, on No. 2's 10% list | **Yes.** No. 9 stops No. 2's 10%. No. 4's 10% remains. | 13:01, November 10, 2025 (rule month 2025-11) |
| Wheat | 1001xxxx (four lines) and wheat flour and meal, on No. 2's 15% list | **Yes.** No. 9 stops No. 2's 15%. No. 4's 10% remains. | 13:01, November 10, 2025 (rule month 2025-11) |

**What MOF's list shows after T6.** The Tariff Department's policy list was read for
the period from August 2025 to November 2026. It has no Tariff Commission notice on US
goods between November 5, 2025 and November 9, 2026:

- **T1 stays in force.** By that list, T1's added 10% on crude and 15% on LNG stay in
  force through the window. The Commission's list is the only place checked; other
  ministries' pages were not.
- **After the window.** A notice of November 9, 2026, titled as an adjustment of the
  added tariffs on US goods, falls after the window. It was not opened.
- **Not read.** The "2026 tariff adjustment scheme" of December 29, 2025 sets MFN and
  provisional rates from January 1, 2026. MFN rates are outside ADR 0042's tariff rows,
  so it was not read.

**Result: the rule table needs no T6 rows beyond soybeans and wheat.** T6's products in
the event table (`1201`, `1001`) are the right ones.

**What these pages settle in the event table's notes** (findings; the event table and
plan 2.7 were not changed):

1. **T1's note.** It says whether the 15% and 10% still apply after the November 2025
   notices "is not confirmed". They do apply: neither No. 9 nor No. 10 touches No. 1,
   and nor did No. 7.
2. **T5's note.** It says the August 2025 extension "was not verified". It is verified:
   No. 7 (May 14, 2025, 90 days), then No. 8 (August 12, 2025, 90 days), then No. 10
   (November 10, 2025, one year to November 10, 2026). So No. 4's added rate is 10%,
   with 24% suspended, from 12:01, May 14, 2025 through the end of the window.
3. **T6's note.** It says the plan "does not give the effective dates" of No. 9 and
   No. 10. Both are in force from 13:01, November 10, 2025, the date the table already
   uses.
4. **The rule table.** T5's suspension must not lapse after No. 7's 90 days: without
   No. 8 and No. 10 the rate on all US goods would have risen by 24 points in August
   2025.

**For the owner:** closing these notes and choosing how the rule table encodes T5's
suspension are owner choices. They are filed as **A19** in
`docs/research/stage2-owner-decisions.md`.

## What the owner confirms

1. The column as it stands, row by row (the ✓ rows above).
2. M1 to M4, each with the proposed option or another.

**Confirmed by the owner, November 10, 2026** (`docs/research/stage2-owner-decisions.md`,
A1, A15 and A19): the column row by row; M1 (a), M2 (a), M3's wording and M4 (a); the
R7/R9 rule kept as written; N5's three event-table notes closed and T5's suspension
given no end date in the window (option (a)). The edits are in plan 1.1(e), 1.1(g) and
2.7 and in `tradeflows/holdout_events.json` (`holdout-events-7`).

Then plan 2.7's note changes from "a check, not the stage-2 confirmation" to
"confirmed at stage 2 (date)". Any M-fix the owner accepts goes into 2.7 (M2 and M4
also into 1.1(g)'s revised paragraph, M1 into 1.1(e)'s notes), in the same edit.
