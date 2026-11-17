# Research question: what country fine-tuning changes in what the agents say and do

**Date:** November 17, 2026. **Status:** Accepted (owner decision, November 17,
2026: Package A of the Milestone 9 options report). The question is
**exploratory**: it was chosen after the Milestone 8 results were seen.

This replaces the proposal's research question (forecast error or choice
error) as the main question of the draft, the poster and the paper. ADR 0030
allowed a replacement if it is recorded in its own decision and labeled
exploratory. The options report compared eight questions and four packages on
six criteria, after an independent review for bias and numbers:
the Milestone 9 research question options report (a private planning page).

## Decision

1. **Main question.** Does training a model on a country's own documents
   change what it says and what it does as that country, beyond what the
   training method alone changes?
   - "Says" is measured by the differentiation check (frozen protocol, version
     2, `docs/research/differentiation-check.md`): blind attribution to a
     country and stance match.
   - "Does" is measured in the 30 holdout runs: bilateral offers, needs met on
     the world market by commodity, and failed market orders.
   - The neutral adapter, trained with the same recipe on topic-matched
     Wikipedia text, separates the effect of the training method from the
     effect of the countries' documents.
2. **Secondary questions.**
   - What document-only fine-tuning does to an agent's behavior, and how much
     of it comes from the method (offers 72, 0, 0 for base, neutral and
     country adapters).
   - Whether the fine-tuning gives a recognizable national viewpoint (own-country
     attribution: China 76%, United States 35%, Russia 12%, Iran 0%; chance
     20%).
   - As a lesson: the usual acceptance checks (document loss, the forgetting
     test, valid JSON) all passed and did not show the loss of offers.
3. **Planned measures reported as not computable, not hidden.**
   - The proposal's forecast-versus-choice question: answered for the base
     model only (Brier 0.314 and 0.288 against the base rate's 0.288 and 0.211;
     selection gap 0.12–0.14); the adapters made no offers, so they have no
     forecasts.
   - C1 and C2 (ADR 0038): not computable, because simulated China imported
     nothing in 74–98% of its commodity-months. They stay the only
     confirmatory comparisons, and nothing replaces them.
4. **What the draft states with every result.**
   - The exploratory label on the question and on every result for it.
   - The three rules added at or during the holdout runs (a market order, a
     selection or a notebook still invalid after one repair is held and
     counted), with their dates and commits.
   - That the exported tables cannot separate "chose to buy nothing" from "no
     order after a failed repair".
   - Five runs per condition and mode, one training seed, one recipe; the
     market differences are not tested unless the test below is run.
   - English-only training documents, labeled Iran estimates, a four-country
     world with a passive world market, one 7B base model.
5. **Work that strengthens the answer before the draft (optional).**
   - A bootstrap or permutation test on the needs-met differences between
     conditions, from the 30 existing runs. No new runs.
   - The owner's hand check of the 29 sampled differentiation answers, which
     gives the judge's agreement with a human.

## Reasons

- Every result in hand bears on it, and the neutral adapter gives a built-in
  control for the method.
- It uses the project's main design decision (per-country fine-tuning, ADR
  0030) and answers the professor's "one brain" concern directly.
- It can be drafted from existing results; the two strengthening steps take
  about two hours and need no new runs.

## Alternatives

From the options report:

- **Package B, keep the proposal's question.** Continuity with the approved
  proposal and no extra work, but its answer covers one model (72 forecasts).
- **Package C, realism after market fixes.** Uses the most of the project, but
  needs code changes and a rerun of about 14 hours; no result before the rough
  draft, and the result would be exploratory anyway.
- **Package D, method lesson.** The strongest controlled result, but the
  effect is already reported in the literature, and it uses little of the
  country and realism work.

## Weaknesses accepted

- The clear country effect is in one country of four (China), in both "says"
  and "does".
- The market differences rest on 5 runs per cell with overlapping ranges.
- The judge gives country labels to generic answers too (the base model's
  answers were attributed to China 6 and the United States 7 times out of 22).

## Consequences

- The draft and poster follow Package A's outline in the options report:
  system; says; does; method against content with the neutral adapter;
  planned measures that could not be computed; limitations.
- The proposal's question stays in the proposal as history, with a note that
  points here.
- Later work fits this question without changing it: a rerun after the market
  fixes adds "does" evidence, and a retraining that restores offers would let
  the forecast-versus-choice question return as a secondary question.
