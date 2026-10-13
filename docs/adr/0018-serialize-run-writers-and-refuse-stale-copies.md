# 0018: Serialize run writers, refuse stale copies and resolve the runs directory once

Date: 2026-10-12. Status: accepted (audit fixes F1-3, F1-4, F1-5, F1-6, M3/F1-2, C3 follow-up).

## Context

- **Overwrite of newer evidence.** The controller writes `traces/<run_id>.json` on
  every checkpoint, whatever copy of the run it holds. Loading an older exported
  copy and choosing "Resume interrupted run" therefore replaced the newer local
  trace with the same `run_id`. The record of the later paid requests was lost.
  Two dashboard servers were also running against the same `runs/`, with nothing
  to stop two sessions from driving one run.
- **Misleading link.** A `?run=` link was set for an uploaded run even when
  `runs/traces` held no such file, or held a different copy.
- **Runs directory.** `SOVEREIGN_RUNS_DIR` set only in `.env` took effect after the
  first live action, which is when the dashboard loaded `.env`. The first paid
  report could write to `./runs/budget.json`. A relative value followed the working
  directory, but the CLI loads `.env` from the repository root.
- **Notebook text.** Model-written notebook text was rendered as Markdown, so
  `$...$` became LaTeX and a remote image URL chosen by an agent was fetched.
- **Country-state bar.** The tab divided last round's consumption by the country's
  current need. After a condition event the ratio could exceed 1, and
  `st.progress` raised and stopped the rest of the page.

## Decision

- **Per-run lock** (`trace.run_lock`). An operating-system advisory lock on
  `.<run_id>.lock` in the trace directory is held for the whole duration of any
  dashboard or CLI action that can write the run: Advance, Run remaining, Retry,
  Reset, Resume and a CLI invocation. The call never waits. A held lock raises
  `RunInUseError`, and the dashboard shows it as a message. The operating system
  drops the lock when the holder closes the descriptor or its process dies, so a
  crash leaves no lock behind. The leftover file is reused, which is how stale
  locks recover. Two sessions in one server exclude each other like two processes.
- **Refuse, do not fork** (`trace.ensure_not_ahead_of_disk`). Inside the lock, the
  copy that is about to write must hold every request the saved trace holds, as an
  exact prefix. Otherwise a `StaleRunError` stops the action before any write or
  model request. This covers resuming an older export, a session left behind by
  another driver, Reset, and CLI `--resume`. An unreadable saved file also stops
  the action, because overwriting it could destroy the only evidence. "Initialize
  new run" skips its courtesy export in these cases and leaves the saved copy.
  A fork to a new `run_id` would need an engine API for re-identifying a run; it is
  out of scope here, and refusing loses nothing. The message tells the user to
  continue from the newer saved copy.
- **Link only for the exact local copy.** After "Load uploaded run", `?run=` is set
  only when the uploaded bytes equal `traces/<run_id>.json`. Otherwise the link is
  cleared.
- **Runs directory once, at startup** (`trace.resolve_runs_dir`). The process
  environment wins. Otherwise only the `SOVEREIGN_RUNS_DIR` key is read from the
  repository `.env` with `dotenv_values`, so no credential is read into the
  process. A relative value, including the default `runs`, is anchored at the
  repository root. The dashboard and the CLI both use it. Previously a relative
  value followed the working directory, so a CLI started outside the repository
  would have used a different directory from the dashboard. The default is the same
  directory when started from the repository root.
- **Literal notebook text.** Notebook fields render with `st.text`, not Markdown.
- **Round-end need.** The Country-state tab scores last round's consumption against
  that round's recorded need, as the round-end table does, and clamps the bar to
  [0, 1].
- **Run controls disabled while a click works.** Streamlit discards the value of a
  widget that renders disabled, so the click cannot be read in the run that
  disables it. Buttons now use an `on_click` callback that names the request. The
  run it starts renders every run control disabled, then performs the requested
  action. A second click can no longer interrupt a paid stage by accident. This
  does not change what any control does.
- **CLI configuration errors** include the validation message, so
  `--conditions changing --rounds N` names the event bounds it needs.

## Consequences

- A refused action explains itself and changes nothing. The user can download the
  run JSON, then continue from the newer saved copy.
- The lock is advisory and local to one machine. It protects two dashboard servers
  and the CLI against each other on the same `runs/`. It cannot protect a copied
  directory.
- Nothing about a recorded trace, request or prompt changes, so no versioned
  contract moves and historical recordings replay unchanged.

## Amendment (October 12 follow-up): code-reload recovery honors the lock and the stale check

When Streamlit reloads the code, the dashboard rebuilds a retained session
(`type(previous) is not EpisodeController`, or a live controller without the new
adapter). That path called the old controller's `export()` and then `resume()` with no
run lock and no stale check. `export()` writes `traces/<run_id>.json`, so a retained
session behind a newer saved copy replaced it and lost the later paid-request records.
The same unguarded `export()` also ran when a retained session with a non-live source was
discarded.

- Recovery builds the text with `encode_trace(previous.snapshot())`, so nothing is
  written before the checks pass, and runs `EpisodeController.resume` (which can
  checkpoint) inside `exclusive_run(previous)`. That is the lock plus
  `ensure_not_ahead_of_disk`, as for every other action. Replay sessions write nothing and
  need neither.
- On `RunInUseError` or `StaleRunError` the dashboard shows the existing message and
  writes nothing. It keeps the retained session as it is. The session is not dropped,
  because it may hold requests the saved copy lacks, and it is not replaced by the saved
  copy, which would silently swap what the user sees. The unrecovered session is not
  driveable (the run controls stay disabled), Download run JSON still works, and the
  user can load the saved copy under Saved trace or initialize a new run. The in-use
  message clears once a later rerun recovers. A stale message does not recover by waiting,
  because the saved copy stays ahead until the user chooses it.
- The discard of a retained non-live session saves it under the same guard and skips
  the save, as "Initialize new run" does, when the saved copy is newer or in use.

No recorded trace, request or prompt changes.
