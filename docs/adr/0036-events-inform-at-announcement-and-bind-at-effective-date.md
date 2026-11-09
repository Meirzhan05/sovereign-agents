# Events reach the models at announcement and bind the engine at their effective date

**Date:** November 3, 2026.
**Status:** Accepted (owner decision, November 3, 2026). Settles the roadmap item "Choose
announcement or effective date for events". Numbered 0036 because 0035 is taken
on the unmerged `claude/milestone4-iran-corpus-8a0458` branch.
**Amended November 3, 2026 (owner):** an event's text reaches the models no
earlier than the month its cited source was published (`information_month`), and
an engine rule binds from the first date a scored link is restricted
(`rule_month`), which moves R9 from March to April.
**Amended November 4, 2026 (owner, PR #49 review):** no scored event's rule binds
before its text reaches the models (`information_month` no later than `rule_month`);
H1, H3 and H4 each gained one dated page from their own month to meet it.
**Amended again November 4, 2026 (owner, second PR #49 review):** a scored event
needs a confirmed `information_month`; an owner decision can move a rule month
through `rule_month_override` without changing the plan's dates; every rule the
Milestone 6 rule table enforces needs its text by its binding month; the table's
`description` is researcher-only.
**Owner decision, November 4, 2026:** H1's rule waits until March (option (a)
below), recorded in `rule_month_override`.

Each of the 38 holdout events has an announcement date, and 12 have a separate
effective date (`tradeflows/holdout_events.json`, `effective_basis` `stated`).
Milestone 6 turns the events into simulation rules: sanctions as blocked pairs,
tariffs as an added cost, price caps and import bans (world rulebook C1 and D1).
One round is one calendar month (ADR 0031), so the question is which month an
event acts in.

The holdout plan already fixes two uses. An event's month `t_e` is its
announcement month (Section 1.0), and its fixed text reaches the models in
`t_e` (Section 3.7). The sanction measure 1.1(g) starts at the effective date
named in Section 2.7. What is open is the engine. Section 3.7 also requires the
text to state "only what that page said on its date", which the amendment turns
into a date rule.

## Decision

Use each date for what it marks.

1. **Information: the month the source was published.** The event's text
   enters the observations allowed to see it in the round of its
   `information_month`: the earliest month in which one of its cited pages was
   published (`source_published`, one date per source). This is `t_e` for 34
   of the 38 events. The text states only what pages published by that month
   said, including the effective date when the page gave it. A fact found only
   on a later page, or on a page whose date is not confirmed, stays out of the
   text. Milestone 6 writes that text; no field of the event table is it.
   `description` and the notes are researcher-only and mix in later facts
   (H1's description has the March to May shut-ins, H4's the September
   blockade and pipeline attack and October STEO prices), so they must never
   be put in an observation.
2. **Rules: the first restriction.** The engine changes access (a closed pair,
   a tariff added to the price, a price cap, an import ban) from `rule_month`:
   the month of the Section 2.7 1.1(g) date when the plan gives one, which is
   the first date trade on a scored link is restricted, and otherwise the
   month of the effective date. A rule ends in the month that contains its end
   date, when a source gives one (T8's surcharge ends 2026-07-24). Only a
   scored event that restricts trade (a tariff, sanction, price cap, import or
   export ban, or blockade) and eases none may carry a 1.1(g) date; validation
   refuses one elsewhere, since it would silently move the rule month. An owner
   decision that moves a rule month is recorded in `rule_month_override`, with
   its reason in `rule_month_note`. H1 is the only event with one (owner
   decision below); both are empty for every other event.
3. **Phased measures get one rule per phase.** R9 phases out Russian LNG and
   pipeline gas on four dates from 2026-04-25 to 2027-09-30; R7's LNG ban
   starts within six months for short-term contracts and on 2027-01-01 for
   long-term ones. The table keeps the event's effective date and lists the
   phases in `date_note`. The Milestone 6 rule table gives each phase its own
   row and date. R9's regulation applies from 2026-03-18, but nothing is
   restricted before the first phase-out, so its first rule binds in April.
4. **One date means one month.** When the plan gives one date
   (`effective_basis` `one_date`), it is both. A month-only date (H3; H2
   until the owner gave it CENTCOM's April dates on November 8, 2026) acts in that
   month.
5. **The text comes no later than the rule.** For a scored event,
   `information_month` must be confirmed and may not be later than
   `rule_month`; validation rejects an event that breaks either. Where the cited pages are all later than the rule,
   a dated page from the rule's month is added, or the event waits on an owner
   decision; the rule is not moved silently.
6. **Every enforced rule has its text in time.** Rule 5 is checked per event,
   on the event's scored links and its earliest page. The Milestone 6 rule
   table has rows the event table cannot see: one per actor (R8's UK cap binds
   on 2026-01-31, but the UK FAQ entry that states it is undated, so its UK
   match is out of the text) and the engine-enforced context-only events D1
   may choose (S5's EU ban on Iranian crude has no dated page, so its text
   never reaches the models). Each enforced row must have text that states it
   from a page published by its binding month: `Event.informs_by(month)` is
   the event-level part of that check, and a row whose fact is only on an
   undated page needs a dated page of its own before it is enforced.

## Reasons

- **It matches what happened.** From the announcement, governments and traders
  knew the measure and could act: buy ahead of a tariff, wind down contracts,
  find other suppliers. Trade stayed legal until the measure bound. Applying
  the rule at announcement would forbid trade that was still legal; showing the
  text only at the effective date would hide public information and remove the
  reaction before a measure binds, which the realism measures compare with
  real flows.
- **It keeps one clock for each restriction.** Section 2.7 dates every
  sanction and restriction for 1.1(g), and leaves to the D1 ADR which of them
  the engine enforces; those are then excluded from 1.1(g). Binding the
  engine's rules at the same 2.7 date means a restriction acts on the same
  date whichever side of that line D1 puts it, and the engine-enforced and
  observed restrictions stay comparable.
- **It changes little at monthly resolution.** Rules bind in the announcement
  month for 33 of the 38 events. Four differ by their dates: T6 (announced
  2025-10-30, effective 2025-11-10), R3 (2025-07-18; the UK cap from
  2025-09-02), R8 (2026-01-15; from 2026-02-01) and R9 (2026-01-26; applies
  2026-03-18, first phase-out 2026-04-25). In each the gap is a period the
  models can act in, which is the behavior the gap should test. The fifth, H1
  (2026-02-28), binds in March by the owner's decision below.
- **No rule binds before the models are told of it.** A rule that closed a link
  rounds before any country could learn why would test nothing the models could
  know, and would read as a reaction delay that the world, not the models,
  caused.
- **Nothing reaches a country before it was public.** The text comes from
  pages published by its `information_month`, so no fact reaches the models in
  a round before the month it was published. The remaining approximation is
  the month: a page from late in a month is shown in that month's round, as a
  rule effective late in a month applies to its whole round.

## Where the source month differs from `t_e`

The cited pages were dated on November 3, 2026 from the date in their URL, the
page's own date line (Treasury, gov.uk and EIA pages, opened that day), the
date the plan gives for the page (T6's and T9's fact sheets) or the STEO
edition in the file name. Two more methods were added on November 4: a Wayback
Machine snapshot taken in the publication month, which also records what a live
page said on that day (the three added pages and R9's REPowerEU page), and a
publication date stated on another dated page (R9's eur-lex source, which was
unreadable, is dated by the REPowerEU page's statement that the regulation was
published in the Official Journal on February 2). The table's
`information_note` gives each case.

- **T6** (`t_e` 2025-10, information 2025-11). All five pages are from
  November: the White House fact sheet of November 1, EO 14357 and EO 14358,
  and MOF's notices of November 5. The October 30 meeting has no cited page.
- **R9** (2026-01, information 2026-02). eur-lex was not readable; the
  Commission's REPowerEU page, as archived on February 3, 2026, says the
  regulation was adopted on January 26, published in the Official Journal on
  February 2 and in force from February 3. No cited page is from January 26.
  Known limit: neither page as read gives the 2026-03-18 application date or
  any phase-out date, so the compliance date 2026-04-25 and the phases in rule
  3 come from the plan alone, and the February text cannot state them. The
  Council's press release of January 26, which may, answered an automated
  fetch with HTTP 403 and was not read.
- **H1, H3 and H4** had no cited page from their own month: the plan's pages are
  EIA's of March 10 and later (H1), July and October (H3), and September and
  October (H4), so their rules would have bound one or two rounds before their
  text. On November 4 one dated page was added to each, after the plan's
  sources: the White House video page "President Donald J. Trump on the United
  States Military Major Combat Operations in Iran" (date line February 28,
  2026), the White House release "President Trump's Iran Agreement Is America
  First in Action" (June 19, 2026, which says the memorandum reopens the strait)
  and the UN News story of 9 July 2026 (three ships struck on July 7, shipping at
  a near-standstill). Their information months are now `t_e`: 2026-02, 2026-06
  and 2026-07. The live pages have since gained links to later stories, so each
  `information_note` cites the Wayback snapshot of the publication day and
  quotes the sentences relied on. The UN News story dates the truce to June 17,
  with EIA's October article; EIA's July release says June 18. H3 keeps the
  month, which all agree on.
- **S4 and S5** (2025-09, information blank). press.un.org answered with a bot
  check, which was not bypassed, and eur-lex was empty, so neither page's date
  is confirmed. Their texts cannot reach the models until a dated page is.
- **R3 and R8** were checked too. Both R3 pages are of July 18, 2025, and the
  UK page states the September 2 cap, so R3's information month is `t_e`. R8's
  UK FAQ entry on the $44.10 cap could not be dated (the page is a running
  document), so its UK match stays out of the text; the EU page of January 15
  keeps R8 in `t_e`.

Scoring months stay at `t_e` (plan Section 1.0). For T6 and R9 the models first
see the event one round after `t_e`, which a reaction delay (1.1f) will show,
though both still learn of it before their rules bind; finding an earlier dated
page would remove the delay.

## Owner decision, November 4, 2026: option (a) for H1

The owner chose option (a): H1's rule waits until March. Without a decision H1's
rule month would be its effective month, 2026-02, since a disruption has no
1.1(g) date. Its rule cuts three links: world and Iranian crude and world LNG to
China (`W>CHN 2709`, `W>CHN 271111`, `IRN>CHN 2709`). The other four scored
links (Russian and US crude and US LNG to China, US crude to the world) are
expected `+` responses for the models to make, not restrictions. The two options
were:

- **(a) The rule waits until March (chosen).** The war began on February 28, the
  last day of the month, and the whole-month rule (Consequences) would cut the
  three links for the whole February round, about four weeks before the war
  existed. The second review notes that real February flows were essentially
  unaffected, so a February cut would be scored against flows that did not move
  (not checked here against the trade data). In March the closure is also on a
  dated page (EIA's press release of March 10), so the rule and the text that
  explains it arrive together.
- **(b) The disruption binds in February.** The rule would keep the plan's date
  and the month-containing-the-date convention every other event follows, with
  a February text that could say only that the war began.

The table records the decision in H1's `rule_month_override` (`2026-03`) with
the reason in `rule_month_note`, so `rule_month` is 2026-03 while the plan's
dates (announcement and effective 2026-02-28) and the blank compliance date stay
as they are. Rule 5 still holds: H1's `information_month` stays 2026-02.

What the models see is unchanged by the decision. In the February round H1's text
can state only that the war began: the added February page is a White House
video page whose title says US major combat operations in Iran began, with no
transcript and nothing on the strait, shipping or oil. UKMTO's advisory 003-26
and the JMIC and MARAD notices of February 28, which discuss the strait,
answered an automated fetch with HTTP 403 and were not read. The closure enters
the text from March, from EIA's March 10 press release, the round the rule
binds.

## Alternatives

- **Announcement date for both.** Simplest: one month per event. It would close
  Russian gas to the EU 3 to 20 months early under R9, apply T6's tariff cut a
  month before it applied and the UK's R3 cap two months early, and show T6's
  November figures in October.
- **Effective date for both.** The models would learn of R9 two months late and
  of T6 a month late, contrary to plan Sections 1.0 and 3.7. Simulated
  reactions would start after the real ones, so direction and reaction-delay
  scores (1.1, 1.1f) would be biased against the models.
- **Information at `t_e` regardless of the source date.** Plan Section 3.7 as
  first written. For T6 and R9 (and H1, H3 and H4 before their added pages) it
  would show facts a round or more before any cited page published them.

## Consequences

- **Mid-month dates.** A rule effective on any day of a month applies to that
  whole month's round: T1 (effective 2025-02-10) closes or taxes the February
  round. This over-applies by up to a month. The alternative, starting from the
  first full month, under-applies by the same amount and would put T1, T3 and
  T4 in a later month than their real effect. This is a parameter the owner can
  change; the recommendation is the month containing the date.
- **Events with no 1.1(g) date** follow their effective date. These are the
  easing events T5, T6, T8, T9 and H3 (the restriction lifts in the effective
  month), the disruptions H1 and H4, the production decisions O1 and O2, and
  the eight context-only events. H1 is the one exception: by the owner's
  decision its rule binds in March, through `rule_month_override`.
- **Different dates for different actors.** T4 (US 2025-04-10, China
  2025-04-12), R3 (EU unverified, UK 2025-09-02) and R8 (EU 2026-02-01, UK
  2026-01-31) carry each side's dates in `date_note`; the rule table gives each
  actor's rule its own date. The 2.7 date is the one for the scored links: for
  T4 that is China's 2025-04-12, since the scored US→CN links follow China's
  rate, and both dates fall in April. R3's EU-side effective date was not
  verified (plan Section 5), so its EU rule needs that date before any holdout
  run.
- **Recording.** Every run records the event table's version and sha256
  (`tradeflows.events.table_identity`), as D1 asks for its access table.
- **Plan edit pending.** The holdout plan's Sections 2.7 and 3.7 gain the two
  rules (engine rules from the first restriction; text from the source's
  month, no later than the rule) and the three added pages in the next edit of
  the plan, on `milestone3-event-probes`. Until then
  this ADR and the table are the record.
