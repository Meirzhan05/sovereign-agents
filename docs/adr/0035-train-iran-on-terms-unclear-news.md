# Train the Iran adapter on Tehran Times and Mehr News

**Date:** November 3, 2026.
**Status:** Accepted (owner decision, November 3, 2026).

Tehran Times and Mehr News are the only large sources of Iranian English text
the corpus could collect. Both allow the collected pages in robots.txt, but
neither gives a clear license, so their articles carry the license class
`terms_unclear`, which the corpus build leaves out by default (phase1-v4).
Without them Iran has 384,450 words, all Security Council speeches, and the
largest country has 91.8 times as many. With them Iran has 6,876,747 words and
the ratio is 5.7 (`corpus/balance_phase1_with_terms_unclear.md`).

## Decision

The country adapters train on the opt-in build:

- version phase1-v4, built with `uv run python -m corpus.build
  --include-terms-unclear`;
- code commit dbe0cfa, clean tree, built November 3, 2026;
- copied to the Stetson server at
  `~/sovereign-agents-data/corpus/phase1-v4-with-terms-unclear`, readable only by
  the owner's account (`iran.jsonl` SHA-256 `b828a439…eff4`, identical to the
  Mac copy).

## Consequences

- The code default stays as it is: a build leaves `terms_unclear` text out
  unless asked, so nothing meant for release can include it by accident. Each
  manifest records `terms_unclear_included`.
- Adapters trained on this build, and data derived from it, are for research use
  in this project and are not released publicly. The corpus copies stay private
  on the owner's Mac and the server account.
- Most of Iran's training text is from state-affiliated outlets. Mehr's
  2,977,736 words are labelled `unknown_origin` because its English service
  mixes original reports with renderings of Persian ones; Tehran Times is
  labelled original English.
- If either site's terms are clarified, or a release is planned, this decision is
  revisited before the release.
