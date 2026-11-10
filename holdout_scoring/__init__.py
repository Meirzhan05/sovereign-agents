"""Scoring pipeline for the Milestone 3 holdout test (plan Sections 1 and 7, ADRs 0038–0039).

Built against synthetic and fixture data only. It has never been run on real
2025–2026 data: the scoring vintage is downloaded only at stage 3, after the
holdout runs (plan 7.3, TM2 and TM6). Schemas and rules: ``README.md``.

Modules:

- :mod:`holdout_scoring.inputs` — reference, simulation, rules and comparator files;
- :mod:`holdout_scoring.shares` — China's import-share error (1.1b) and the ME2 pool;
- :mod:`holdout_scoring.baselines` — no change, trend and seasonal with BA2's rules;
- :mod:`holdout_scoring.bootstrap` — SS3's circular block bootstrap;
- :mod:`holdout_scoring.confirmatory` — C1, C2, Holm, SS1, 1.4(b), TM3;
- :mod:`holdout_scoring.forecasts` — BA3's base rate with Brier and log scores;
- :mod:`holdout_scoring.clusters` — cluster windows and the ME3, ME4 and ME8 pools;
- :mod:`holdout_scoring.jan_feb` — TM2 check 3: combined January–February values;
- :mod:`holdout_scoring.estimate_crude` — ME2's estimate-based crude secondary (ADR 0039).
- :mod:`holdout_scoring.measure_inputs` — scored links and the engine's fixed inputs;
- :mod:`holdout_scoring.links` — 1.1(a), (c) and (d) with re-freeze 1's additions;
- :mod:`holdout_scoring.reachability` — 1.1(b)'s reachability diagnostic;
- :mod:`holdout_scoring.responses` — 1.1(e) and (f) per cluster and pooled;
- :mod:`holdout_scoring.sanctions` — 1.1(g);
- :mod:`holdout_scoring.report` — means over runs with the range.
"""
