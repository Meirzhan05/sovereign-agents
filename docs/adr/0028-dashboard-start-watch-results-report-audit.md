# The dashboard is a start page plus Watch, Results, Report and Audit views

On October 13, 2026, the owner found the dashboard overwhelming and hard to
follow before, during and after a run, asked for much less unnecessary text,
asked that milestone labels ("M4") stop appearing in the interface, and approved
a redesign that splits the single long page into views by purpose.

With no run open, the start page explains the experiment in one paragraph and
the four steps of every turn, lists recordings by start time, conditions,
rounds, status and their first-four → last-four needs met and forecast error,
each with an **Open** button, and keeps the new-run preview and saved reports
behind expanders. With a run open, the header and country strip stay on top and
four lazily rendered tabs follow:

- **Watch**: one button per round (◆ marks a condition change), the trade map,
  the conversation feed and "Look inside a turn" (notebook, options and
  forecasts, exact model inputs and outputs). The duplicate exchange card and
  the Turn inspector tab are removed; the feed carries the same facts.
- **Results**: the agreed within-run comparison as one sentence and three
  measures, then the research question in two halves (forecast error per round;
  per-round choice gap), needs met per round, a by-country table, all measures,
  and the before/after evidence around condition changes.
- **Report**: the report writer, unchanged in behavior.
- **Audit**: run details, model IDs returned by the provider, country state,
  every turn, observations, notebook versions and every recorded attempt.

Interface text names rules in plain words ("changing conditions", "earlier
rules", "configuration version 8") instead of milestone labels. Internal
identifiers, recorded rules versions, validation errors and frozen report
evidence are unchanged, so recordings, replay and saved reports keep their
meaning and integrity checks.

Performance follows from the same split. Each tab renders only while open.
Recording summaries are cached by file path, size and modification time;
opening a recording still validates it in full. The report view caches its
display-only cost preview by source digest; the paid action re-derives
everything. Opening the largest saved run went from over 80 seconds to about 2.

Nothing in the engine, scoring, observations, experiment rules, paid-action
opt-in (ADR 0024) or spending accounting changes.
