# Event texts: checklist for the second reader

> **Superseded, November 12, 2026.** The owner decided that the event texts need no
> second reader (stage-2 decision A6, `docs/research/stage2-owner-decisions.md`). This
> checklist is kept as a record. The `second_reader` field it describes was removed from
> `tradeflows/holdout_event_texts.json`; the owner freezes the file directly.

**Date:** November 7, 2026; reworked November 8, 2026 to ADR 0044's accepted template.
**For:** the second reader of holdout plan 3.7, before the event-text file is frozen
(Section 7, TM6, stage 2).
**File:** `tradeflows/holdout_event_texts.json`, version `holdout-event-texts-4`. It is a
draft. No text has been checked yet, every `second_reader.status` is `not checked`, and
`frozen` is empty.

The second reader's check and the freeze are the owner's steps. Nothing in this branch
marks either done.

## What the file holds

- **37 texts for 36 events.** Every event with a confirmed `information_month` has one.
  H1 has two versions, as ADR 0036 requires. Version 1 is shown from 2026-02 and names
  only the war. Version 2 is shown from 2026-03 and adds the closure from EIA's March 10
  release.
- **S4 and S5 have no text.** Neither has a confirmed information month, so neither ever
  reaches the models (ADR 0036). They are listed under `not_shown`.
- **The form follows ADR 0044's template.** The owner accepted ADR 0044 on November 7,
  2026 with every recommended value; it is on master (PR #62). The template
  is written once, in `tradeflows/event_texts.py`.
  - **One part per page used:** `[Month D, YYYY], [publisher]: [actor] [announced |
    reported] [measure type] on [commodities] ([rates, volumes, caps and conditions the
    page states]), effective [date].`
  - **Then one whole sentence quoted from a page.** At most 60 words in all.
  - **"reported" with an empty actor** keeps a claim attributed to the page that makes
    it. The White House fact sheets (T6, T9), the EIA reports (O1–O5, H1 v2), the
    White House release on H3 and UN News (H4) use it.
  - **`text` and `one_line` are rendered from the fields** (`parts`, `quote`). Validation
    fails if they differ. `one_line` is the entry for the recent-events list (ADR 0044,
    Decision 2).
- **Measure types.** ADR 0044 names seven: tariff, sanction designation, import ban,
  price cap, production decision, military action and agreement. The template adds seven
  more, which events need and those seven do not describe:
  - tariff reduction;
  - sanctions package;
  - reimposition of sanctions;
  - purchase commitment;
  - blockade;
  - shipping disruption;
  - membership change.

  They are part of the template, so check them with it (item G8).
- **Quotes.**
  - **29 texts have one whole quoted sentence.**
  - **T1 and T3 have none.** Their pages are Chinese with no official English version
    (ADR 0044, Language).
  - **Six have none for a reason that needs the owner.** They are listed in
    `deviations_pending`; see "Owner decisions" below.
- **Each text records:**
  - its pages: URL, publication date, the copy read, access date and the sha256 of the
    bytes read;
  - verbatim **excerpts** from those pages that support every field and the quote;
  - **reader notes** on what was left out and why.
- **Only `text` and `one_line` reach a model,** through
  `tradeflows.event_texts.observation_events`:
  - the full text in its version's month and the next;
  - then the one-line entry for six more rounds;
  - then nothing.

  It refuses a file that is not frozen with every text checked, unless a caller passes
  `require_frozen=False`. That is for tests and test-world development only.

## How the texts were written

- **Pages read.** Only the event's cited pages published by the month the text is shown
  from were used (ADR 0036, rule 1).
  - The publication-month Wayback snapshot was read wherever one exists, so the text
    follows what the page said on its date, not today's copy. White House pages, for
    example, now link later actions.
  - Five pages had no snapshot from their month: R1, R3's EU page, R11, and the August
    2025 and February 2026 STEOs (O2, O4). For these the live copy of November 7, 2026
    was read, labeled `live copy` in `sources`.
- **Pages not used.** Later pages the event table cites were not used: H1's April and
  May EIA pages, H2's May STEO, H3's July and October EIA pages, and H4's September STEO
  and EIA article. They report outcomes (shut-ins, prices), not the announcement. H2's
  two April reprints (Seapower Magazine, Korea Times) repeat CENTCOM's release and were
  not used either.
- **H2 was rewritten on November 8, 2026** (file version `holdout-event-texts-3`), after
  the owner moved H2 to April 2026: the blockade was announced April 12 and began April
  13. Its text is now from CENTCOM's release of April 12 (the Wayback copy of that day),
  shown from the April round. The main session wrote it with the same template and
  checks; no subagent was used.
- **Who drafted them.** Claude subagents drafted the texts from the saved page text,
  under one brief. They reworked them on November 8 under a second brief, for the
  template.
  - A script checked each text.
  - The main session reviewed the rendered texts once.
  - A person has not read them.
- **Trade-data blindness (TM6).** The drafting read only the passages on each decision.
  - From the STEO PDFs, only the paragraphs on OPEC+, the strait and the blockade were
    read, not the tables. The drafters report briefly seeing table and price lines while
    searching; none was copied.
  - No trade figure by origin or destination and no market price is in a text or an
    excerpt.
  - The reader notes name what was left out by kind ("a dollar value of past
    purchases"), never the figure.
  - A script checked that no note holds a number missing from its text and excerpts.
    The only numbers in notes are ADR, version and section numbers.

## Checks already run by machine

`python -m tradeflows.event_texts` runs these checks, and each has a test in
`tradeflows/tests/test_event_texts.py`.

- **Coverage and versions:**
  - every event with an information month has a first text shown from that month;
  - versions are numbered 1, 2, … and shown from strictly increasing YYYY-MM months;
  - S4 and S5 have no text and are listed in `not_shown`, and nothing else is;
  - the file's version, and the event table's version and sha256, match.
- **Pages:**
  - every page is one the event cites;
  - each page's `published` date agrees with the event table's `source_published` for
    the same URL;
  - each page is published no later than the month its text is shown from, and the
    newest is from that month;
  - every page has `read_from`, `accessed` and `sha256`, and at least one excerpt;
  - every excerpt cites a listed page, and Chinese excerpts have an English rendering.
- **Template:**
  - every part has a date, publisher, verb and measure type from the template's lists,
    and cites a listed page;
  - **a part's date is its own page's date**, so one page's facts never sit under
    another page's date;
  - `text` and `one_line` equal the rendering of the fields;
  - at most 60 words.
- **Quote:**
  - it is one whole sentence: a capital first, a full stop (or ! or ?) last, and no
    double quotation mark;
  - it comes from an English page and is found in the excerpts;
  - if there is none, the reason is either the Chinese-only rule or an owner-pending
    deviation listed in `deviations_pending`.
- **Numbers.** Numerals are compared by value, so `47.60` and `$47,60` are the same and
  `47.6` does not pass on a stray `6`. Spelled-out number words such as "three" and
  "eight" must also appear in the excerpts, as words or digits. Only the excerpts' page
  text counts: an English gloss of a Chinese excerpt is not evidence.
  - **Limit:** "a year" or "a dozen" are not read as numbers.
- **Words.** No researcher vocabulary or hindsight word may appear outside the quote:
  - event IDs, "scored", "cluster", "teapot" and HS codes;
  - "later", "eventually", "led to" and others.
- **The 3.5 phrase scan, on `text` and `one_line`.** Every phrase of `phrases-v1` and
  `phrases-v2` is matched in order, allowing up to two other words between its words,
  after case, quote marks, dashes and punctuation are normalized. So "16th Russia
  sanctions package" matches `16th package`, and "United Arab Emirates (UAE) left OPEC"
  matches `UAE left OPEC`. A non-generic phrase may not appear in a text shown before the
  month it first became public.
  - **Result on November 8:** no leak.
  - **Limit:** a paraphrase ("the sixteenth set of measures") is not caught. That is for
    you to catch (G2, G5).
- **`--pages DIR`** checks that every excerpt is on one line of `DIR/<key>.txt`. All passed
  on November 8 against the saved snapshot and live copies.
- **Freeze.** A file marked `frozen` must have every text `checked`.

What no script can check is your part: whether each text says only what its pages said,
and whether its wording carries hindsight.

## How to check

1. Open each text's pages at the URL in `read_from`: the Wayback snapshot, or the live
   page for the five live copies. Compare the snapshot's date with `published`.
2. For each text, work through the general checks, then the points listed for that text.
3. Record the result in the text's `second_reader` block:
   - `status`: `checked`, or `changes requested`;
   - your name, the date and any comments.

   To change a text, change its fields (`parts`, `quote`), then re-render `text` and
   `one_line` with `render_text` and `render_one_line`. Rerun the command below; it must
   print `valid`. Then update `TEXTS_SHA256` in the test file.
4. **Freezing** is the owner's decision, made when every text is `checked` and every
   deviation is decided. At that point:
   - set `frozen` to the date and sha256;
   - give the file a new `file_version`;
   - record its sha256 in `STATUS.md`.

   Every run records the file's sha256 (`tradeflows.event_texts.file_identity`).

```bash
uv run python -m tradeflows.event_texts
```

To check excerpts against pages you fetched yourself, name each page's text `<key>.txt`
(the `key` in `sources`, e.g. `T4_1.txt`), then:

```bash
uv run python -m tradeflows.event_texts --pages /path/to/page-texts
```

## General checks (every text)

- **G1. Only the page.** Every fact in a part appears on that part's page, dated as
  listed. Nothing comes from memory or from a later page.
- **G2. No hindsight.** The text states no effect, outcome, market reaction or price,
  and no later or other event. Its wording does not hint at one: no emphasis a reader
  would add only if they knew what followed.
- **G3. Dates.** Each part's date is its own page's date. The effective date and rates
  are as the page states them.
- **G4. Quote.** The quoted sentence is verbatim and whole, and it is from the page its
  `quote.page_key` names.
- **G5. Phrase months.** For the phrases the command lists against this text, the month
  in `V1_PHRASE_MONTHS` (or the event's information month, for `phrases-v2`) is when
  the phrase first became public.
- **G6. Neutral and not misleading.** The fields' selection does not give a wrong idea
  of the measure. A claim (a commitment, a purpose) is attributed to its publisher, not
  stated as fact.
- **G7. Translation (Chinese pages: T1, T3, T4's and T5's China notices, T6's MOF
  notices).** Each excerpt's `en` rendering is faithful, and the fields follow it.
- **G8. The template itself.** Check the wording once: the frame, the verbs and the
  measure-type phrases in `MEASURES`. It is a 2026 text (TM1).

## Points to check per text

These come from each text's `reader_notes`, which give the full reasoning.

| Text | Shown from | Pages | Look at |
|---|---|---|---|
| T1 | 2025-02 | MOF notice (zh) | "Large-displacement cars" for 大排量汽车; the US tariff the notice cites as its reason is left out |
| T2 | 2025-03 | White House EO | **Quote deviation (owner).** The actor is "the US President", since the page has no signature line; no effective date is stated |
| T3 | 2025-03 | MOF notice (zh) | The in-transit exemption is left out; the commodities list names only wheat and soybeans, and the full list is in the terms |
| T4 | 2025-04 | White House EO; MOF notice (zh) | **Quote deviation (owner).** Two parts: April 9 (US) and April 11 (China) |
| T5 | 2025-05 | Joint statement; MOF notice (zh) | Separate parts for May 12 and May 13. Does the quote (the consultation-mechanism sentence) serve, since it does not state the tariff cut? |
| T6 | 2025-11 | Fact sheet, EOs, MOF notices | **Quote deviation (owner).** Three parts: November 1, fact sheet ("reported"); November 4, EO; November 5, MOF. The reciprocal-tariff EO and MOF Notice No. 10 are kept as excerpts but not used. "By end-2025" renders "the last two months of 2025" |
| T7 | 2026-02 | White House EO | The quote is the monitoring sentence, the tariff's trigger, not the operative sentence |
| T8 | 2026-02 | White House EO; proclamation | Two parts of the same date. The part on ending the IEEPA duties names the orders by country |
| T9 | 2026-05 | White House fact sheet | "Reported": the farm figure is only in the quote, attributed. The quote refers to the October 2025 soybean commitments, which were public by then |
| S1 | 2025-02 | NSPM-2 | The quote is the preamble sentence on maximum pressure. "Sanctions package" is a stretch for a directive |
| S2 | 2025-03 | Treasury | Purchase values left out (trade figures) |
| S3 | 2025-04 | Treasury | Quote: the designation sentence |
| S9 | 2025-05 | Treasury | The quote has "teapot" (allowed inside a quote) |
| S6 | 2025-10 | gov.uk | The page does not mention oil; nothing should imply it |
| S7 | 2025-10 | Treasury | Quote: the "fourth round" sentence |
| S8 | 2026-04 | Treasury | The quote is the opening sentence, with "teapot". "One of Iran's largest customers" is left out as a trade-share claim: admissible? |
| R1 | 2025-02 | EU (live copy) | Live copy: confirm it against the page as of February 24, 2025 if an archive copy appears |
| R2 | 2025-05 | EU | The Sakhalin-2 exemption to 28 June 2026 is a stated term, not an outcome |
| R3 | 2025-07 | EU (live copy); gov.uk | Two parts. The UK cap's effective date is September 2, 2025; the EU page gives no start date for its cap |
| R4 | 2025-07 | gov.uk | Named firms; cargo values left out. The quote calls the sectors "Putin's" |
| R5 | 2025-10 | gov.uk | The refined-products ban is paraphrased. A shorter but rhetorical quote was not used |
| R6 | 2025-10 | Treasury; OFAC | One part, from the Treasury release. General License 126 (on the OFAC page) is kept as an excerpt only: should it replace the secondary-sanctions clause? |
| R7 | 2025-10 | EU | "Within six months" drops "of entry into force", because the page gives no entry date. The quote's "EUropean" is the page's own spelling |
| R8 | 2026-01 | EU | The quote keeps the page's decimal comma ($44,10). The 15%-below-market rule is left out (it implies a market price). The UK match is excluded (undated FAQ, ADR 0036) |
| R9 | 2026-02 | REPowerEU (snapshot of February 3) | "Regulation EU/261/2026" as the page writes it. The page gives no phase-out dates (ADR 0036's known limit) |
| R10 | 2026-04 | EU | "Start set by the Council" |
| R11 | 2026-07 | EU (live copy) | Live copy. The quote is the adoption sentence; the sentence naming the closure of the strait is kept as an alternative excerpt |
| O1 | 2025-04 | April 2025 STEO | The date is from the STEO's cover. The quote runs across PDF lines, stored as consecutive excerpts |
| O2 | 2025-08 | August 2025 STEO (live copy) | "By September of this year" is the page's wording |
| O3 | 2025-11 | November 2025 STEO | The quote includes EIA's stated reason ("lower expected seasonal demand"), inside the quotation marks |
| O4 | 2026-02 | February 2026 STEO (live copy) | — |
| O5 | 2026-05 | EIA press release | Effective May 1, 2026 |
| H1 v1 | 2026-02 | White House video page | **Quote deviation (owner):** the page is a title only. "Announced" rests on the title |
| H1 v2 | 2026-03 | Same, plus EIA March 10 release | **Quote deviation (accepted by the owner, November 10).** The terms end at "effective closure of the Strait of Hormuz": the reduced flows were dropped as a same-day effect (owner, A4). Is "a shipping disruption on petroleum and liquefied natural gas" still supported by the page without them? |
| H2 | 2026-04 | CENTCOM release (snapshot of April 12) | Rewritten November 8 (owner moved H2 to April). "Announced"; no commodity, since the release names none. The quote is the release's limit on the blockade. "Impartially" stays out (owner, November 10, A5) |
| H3 | 2026-06 | White House release (snapshot of June 19) | "Reported". The White House's claims (no nuclear weapon, the strait reopened) are not stated. The quote is its lead sentence ("historic breakthrough") |
| H4 | 2026-07 | UN News (snapshot of July 9) | **Quote deviation (accepted by the owner, November 10).** No truce and no "renewed". "Tuesday" and "Thursday" are kept from the page. The near-standstill was dropped as a same-day effect (owner, A4); check that "hostilities between the United States and Iran reported" says no more than the page (the page's place and day belong to the standstill) |

## Owner decisions

**Decided by the owner, November 10, 2026** (`docs/research/stage2-owner-decisions.md`,
A2–A6; file `holdout-event-texts-4`):
- 1: the six texts are accepted without a quote, each a recorded deviation from ADR
  0044. They are now listed in `deviations_accepted`, and their `quote_missing` starts
  `owner-accepted: `.
- 2: the seven added measure types are accepted.
- 3: the same-day effects are dropped. H1 v2's terms now end at "effective closure of
  the Strait of Hormuz"; H4's read "three merchant ships reportedly struck on Tuesday
  while transiting the Strait of Hormuz; hostilities between the United States and Iran
  reported". **The second reader should check H4's new wording against the page** (H4
  row above). It keeps the strikes and the hostilities as two facts and does not link
  them, and it gives the hostilities no place or day, since on the page those belong to
  the standstill.
- H2: "impartially" stays out.
- The second reader: a person the owner will name. Every text is still `not checked`
  and the file is not frozen.

The items as they were put to the owner:

1. **Six quote deviations (`deviations_pending`).** ADR 0044 asks for one quoted
   sentence. For these six, no whole sentence of an English page fits the template
   within 60 words, or none can be quoted without breaking a rule. The reasons, each in
   full in the file:
   - **T2:** the only sentence that states the measure carries the rates in double
     quotation marks and is too long.
   - **T4:** the US order states the rise only in schedule-amendment clauses, and its
     shortest whole sentence does not fit with both parts. China's notice is Chinese only.
   - **T6:** three dated parts already take the 60 words. Dropping the executive-order
     part would let a 16-word fact-sheet sentence fit.
   - **H1 v1:** the page is a title only.
   - **H1 v2:** every EIA sentence that names the strait also states a price or a
     production assumption.
   - **H4:** every sentence on the strikes says "renewed", mentions the truce, or gives
     a price.

   The options for each: accept the text without a quote (a recorded deviation from ADR
   0044), allow a longer text, allow a clause instead of a whole sentence, or drop a
   part.
2. **The seven added measure types** (see "What the file holds").
3. **Pages that report effects on their own date:** H1 v2 (reduced flows) and H4
   (near-standstill). Plan 3.7 forbids "later effects", and these are effects reported
   on the page's own date. The texts keep them; the owner may prefer to drop them. (H2's
   May quote on the standstill is gone: H2 is now written from CENTCOM's April
   announcement.)
4. **Versions after the first.** Only H1 has a second version, because ADR 0036 says the
   closure enters from March. The later pages of H1, H2, H3 and H4 report outcomes, so they
   add no version.
5. **Plan 3.7 says "one fixed text per event".** H1's two versions follow ADR 0036, and
   the duration rule follows ADR 0044. Both ADRs leave a 3.7 plan edit pending.

## Other 2026 texts (TM1)

TM1 extends the same rule to every text written in 2026 that a model sees or the engine
builds in: prompts, observation templates, engine-rule text, friction descriptions and
adapter recipe documents. Such a text states no fact, number, date or named entity from
after December 2024. The versions of these texts for the real-data runs do not exist
yet: the Milestone 6 observation builder, rule text and frictions (ADRs 0041–0045) and
the adapter recipes (Milestone 7) are unwritten.

`python -m tradeflows.event_texts --scan PATH` runs the TM1 scan.
- **What it reads:** `.py`, `.md`, `.json`, `.yaml`, `.yml`, `.txt`, `.toml`, `.jinja`
  and `.j2` files under a folder.
- **What it flags:** every holdout phrase (with the same gap matching), and every whole
  year from 2025 to 2030. `2048` is not flagged.
- **Result on the current `sovereign_agents/` folder:** it flags version labels and code
  comments, for example `real-shaped-storage-2026-10-26` and `v1-autonomous-2026-10-07`.
  None is prompt wording.

**For the real-data observation builder:** no dated version label may reach an
observation, since "2026" in a prompt tells the model the date. Each of those texts
needs this scan and a second reader's check before any holdout run.
