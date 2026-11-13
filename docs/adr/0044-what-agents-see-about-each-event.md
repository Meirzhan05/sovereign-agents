# What the country models see about each event

**Date:** November 5, 2026. **Status:** Accepted (owner decision, November 7, 2026): every recommended value in [Parameters to choose](#parameters-to-choose). No engine code is written.
Builds on ADR 0036 (accepted, amended November 3–4): an event's text reaches
the models from its `information_month` and states only what pages published
by then said; its rules bind from `rule_month`. Follows holdout plan 3.7
("Hindsight in text this project writes") and TM1's text rule. Companions:
ADRs 0041, 0042, 0043, 0045.

Every choice this ADR cannot make for the owner is marked **Owner choice**, with
a recommendation. The full list is in [Parameters to choose](#parameters-to-choose).

## Context

ADR 0036 and plan 3.7 already fix:

- **When:** a text enters observations in the round of its event's
  `information_month`, never earlier, and no later than its rule binds (rules 1,
  5 and 6). S4 and S5 have no confirmed information month, so their texts never
  reach the models.
- **What:** one fixed text per event, written before any holdout run from the
  cited pages, stating only what pages published by the information month
  said. Quotes from those pages are allowed. No later effects, outcomes,
  prices or other events. The event table's `description` and notes are
  researcher-only.
- **Checks:** the texts live in one versioned file whose hash is recorded in
  every run; a second reader checks each text against its pages, and the 3.5
  phrase scan runs on it, at stage 2 (TM6).
- **To whom:** "only to the countries the observation rules allow"
  (`AGENTS.md`: own state, public rules, own interactions; no other country's
  private state, no undisclosed future changes).

Left open, and decided here: which countries see a text, for how long, in what
form, which events are shown at all, how an engine rule appears once it binds,
and what agents see in the comparison and development windows.

Thirty-six of the 38 events have an information month. They cluster: at most
five texts reach the models in one month (October 2025: S6, S7, R5, R6, R7;
February 2026: T7, T8, R9, O4, H1).

## What must never reach a model

From the event table and plan Section 2, researcher-only:

- the scored links and expected directions (2.7), clusters (2.8) and the
  1.1(g) dates as such;
- `description`, `note`, `date_note`, `information_note` and every other note;
- `anticipation`, `known`, `known_source` and the excluded months;
- any fact, number or date found only on a later page or an undated page
  (ADR 0036 rule 1);
- the rule table's magnitudes where they come from data rather than a page
  (for example ADR 0042's `g_k`) as fields of their own; the country sees the
  effect on its own menu or market request (Decision 5), not the computation.

**What "researcher-only" means for `g_k`** (reconciled with Decision 5, PR
#62 review, November 8, 2026). Decision 5 shows a country its own market
limit, `(1 − g_k)` × its lagged need, and it sees its need, so it can work out
its own `g_k`. That is allowed: `g_k` uses only 2024 trade data, so the
inference reveals no future fact and no other country's private state. The
rule is that no observation carries `g_k`, another country's limit or any
other rule-table computation as a field; a country's own limit is its own
state. The secrecy test checks exactly that.

The secrecy tests gain one case per field in this list.

## Decision 1: who sees an event's text (owner choice)

- **V1, all four countries (recommended).** Every event is a public
  announcement on an official page. Real governments and traders all read
  them. Hiding a published tariff from a rival exporter would hide public
  information (the reason ADR 0036 gives for showing texts at announcement).
- **V2, the actors and targets only** (the table's `actor` and `target`).
  Fewer tokens per request, but Russia would not learn of US sanctions on
  Chinese buyers of Iranian oil, which change who competes for China's crude.
- **V3, countries on the event's scored links.** Rejected: it would select the
  audience with the researcher's hypothesis (2.7), which itself must stay
  hidden.

## Decision 2: how long a text stays (owner choice)

- **Full text for two rounds, then a one-line entry for six (recommended).**
  The full text is shown in its information month and the next round. After
  that a one-line entry (date, actor, measure and commodities, taken from the
  text) stays in a "recent events" list for six more rounds, the length of the
  interaction history. Older events live only in the country's own notebook.
  Two full rounds let a country react in the month after an event late in the
  month (H1, February 28).
- The information month only: smallest prompts, but an event on the last day
  of a month gets one round of attention.
- Every past event, always: up to 36 texts by August 2026, which rulebook E3
  warns against for a 7B model.

**Later pages.** An event can gain facts from a cited page published in a
later month. ADR 0036 gives H1 this shape: its February text names only the
war, and the closure enters the text from March, from EIA's March 10 release.
Such an event has one dated version per month in which a cited page adds a
fact. Each version is checked like a text, and each new version starts its own
two full rounds.

A text appears in every request of the rounds it is current in (forecast,
selection, responses, market, notebook), because each request is built fresh
and no conversation is retained. It is one block, "Public events", placed after
the public rules.

## Decision 3: the form of a text (owner choice)

- **A fixed template plus one quoted sentence (recommended).** Fields, each
  filled from the pages: date of the page; actor; measure type (tariff,
  sanction designation, import ban, price cap, production decision, military
  action, agreement); commodities named on the page; rates, volumes or caps
  stated on the page; effective date if the page states it. Then one sentence
  quoted from the page, in quotation marks. At most 60 words. The template is
  written once, in neutral words, and gets the 3.5 phrase scan and the second
  reader's check with the texts (TM1's text rule). A template limits what
  2026 wording can carry, the hindsight route TM1 names.
- Free text written per event by the researcher, as 3.7 allows: reads more
  naturally, but every sentence is a new chance for hindsight in the wording.
- The quoted page text only: no hindsight in wording, but announcements are
  long and the relevant sentence is often not the first.

**Language.** Olmo 3 is English only (ADR 0031). Where the cited page is in
Chinese (T1, T3, T4, T5's MOF notices), the template is filled in English from
the page, and the quoted sentence comes from an official English version if one
exists for that date; otherwise there is no quote and the second reader checks
the translation of each field. The text records which.

**Example of the template's shape** (field names, not a draft text):
`[page date] [actor] announced [measure] on [commodities] [from effective date,
if stated]. "[sentence from the page]"`

## Decision 4: which events are shown (owner choice)

- **Every event with a confirmed information month, including context-only
  and known events (recommended).** Plan 1.0 already says context-only events
  "appear in the observations but are not scored". A known event (plan 3.4, 6a)
  is excluded from scoring because the model may already know it, not because
  it did not happen; hiding it would make the world contradict what the model
  knows (rulebook E1). T1, T2, T4, T5, S1, O1 and O2 are shown like any other.
- Scored events only: the world would omit S4–S6, R11, O3–O5 and T2, which
  real governments read.

S4 and S5 stay unshown until a dated page is confirmed (ADR 0036).

## Decision 5: how a binding rule appears

Once an access row binds (ADR 0042), every country whose own menu or market
request it changes sees the effect in its own state, labeled with the event ID
its text used: a closed partner or market in that series, a tariff on a menu
cell (shown to both buyer and seller, since both see the cell), or a limit on
its market order. That is the country's own state, so it is shown from
`rule_month` whether or not the text is still in the "Public events" block.
ADR 0036 rule 6 guarantees the text came no later.

A country does not see rules that change only other countries' options (for
example the market's limit on China's crude supply under H1, from Russia's
side), except through the
public text and its own interactions. No magnitude computed from data is shown
as a number other than the country's own limit.

## Decision 6: the comparison and development windows

The same rules apply to the dated rows ADR 0043 Decision 6 adds for those
windows: a text from the row's page, from its information month, with the same
template and checks. Those texts state only pre-2025 facts, so TM1's text rule
is met by construction; they still get the second reader's check.

## Not events

- **Prices** reach the models as `W(t−1)` in the menu (ADR 0041), not as event
  text. No event text quotes a price.
- **Other countries' statistics** (rulebook D2) are not decided here. Until a
  D2 ADR, no partner's need or sell amount is shown; partners are known
  through public rules, event texts and the country's own interactions.

## Holdout measures this touches

| Measure | Change |
|---|---|
| 3.7 Event descriptions | Plan edit: audience (V1), duration (two full rounds, six one-line), template and quote, language rule, known and context-only events shown, and dated versions of one event's text (3.7 says "one fixed text per event"). Joins the edit ADR 0036 already left pending. |
| 1.1(e), (f) | Definitions unchanged. Text timing as ADR 0036 and ME8. A text shown for two rounds does not change when the models first learn of an event. |
| 1.2(a) Swap panel | Replayed observations include the texts as recorded. |
| 1.4(a) Parser | Ignores event IDs and quoted text when extracting stated actions. |
| TM1, TM6 stage 2 | The template is a 2026 text: phrase scan and second reader with the event-text file. The file's version and sha256 are recorded in every run. |

C1, C2 and every other measure are unchanged.

## Prompt size (rulebook E3)

At most five full texts of 60 words in one month (October 2025, February 2026),
plus the previous month's: about 600 words in the worst round, usually under
250. The one-line list adds about 12 words per event. Each adapter must pass the
existing validation on test-world observations that carry a five-text block
before any genuine run.

## Versioning

The observation builder of the real-data version reads the event-text file and
the rule table by version and hash, both recorded. Earlier versions keep their
own event notices ("conditions may change").

## Parameters to choose

| Owner choice | Recommended | Alternatives |
|---|---|---|
| Audience | V1, all four countries | V2 actors and targets; V3 scored-link countries (rejected) |
| Duration | Full text two rounds, one-line entry six more | Information month only; always |
| Form | Template plus one quoted sentence, at most 60 words | Free text per event; quote only |
| Events shown | Every event with a confirmed information month, context-only and known included | Scored events only |
| Binding rules | Shown in own state from `rule_month`, labeled with the event ID | — |
| Partner statistics | None until a D2 ADR | — |

## Deviation recorded November 12, 2026

The owner decided that the event texts need no second reader (stage-2 decision A6,
`docs/research/stage2-owner-decisions.md`). The checks that stay are the 3.5 phrase
scan and the machine checks in `tradeflows.event_texts` (template, quotes, numbers,
page dates, hindsight words). Nobody other than the texts' writer reads them against
their pages before the owner freezes the file. Where this ADR, plan 3.7 or TM6 say a
second reader checks the texts or the translations of Chinese pages, that check is
dropped. The file no longer stores a `second_reader` field, and a frozen file is
served without one.

## Consequences

- One event-text file (English, versioned, hashed), one template, and their
  stage-2 checks are the deliverables after acceptance.
- Secrecy tests: each researcher-only field, texts before their information
  month, one-line entries after their window, rule effects on other
  countries' options.
- Requests grow by up to about 600 words in two rounds of the test window.
