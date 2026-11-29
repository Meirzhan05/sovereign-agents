# Fixed study files

The code reads these files. They were fixed before the results they affect were
produced, so do not edit them.

| File | What it is | Read by |
| --- | --- | --- |
| `policy-questions.md` | The 24 questions of the policy-question check, the answer scale of each question, the position each government is expected to take, and the scoring rules | `probes/differentiation.py`, which refuses to run if the file has changed |
| `event-phrases/phrases-v1.json`, `event-phrases/phrases-v2.json` | Phrases that name the real-world events of the test period (January 2025 – August 2026) | `corpus/screen.py`, which removes training documents that mention these events, and `tradeflows/event_texts.py` |
| `comparison-forecast.json` | The simple forecast that the simulated trade is compared with ("no change" from the last known month, for all five commodities) and the data it was chosen from | `tradeflows/comparator.py` and the scoring in `holdout_scoring/` |
| `known-events-2026-11-16.json` | The test-period events that the model may already know from its training data, fixed on November 16, 2026. Scoring leaves out the trade links these events affect, in the months around each event | `holdout_scoring/build_reference.py` |
