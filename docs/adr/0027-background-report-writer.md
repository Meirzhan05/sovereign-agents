# Report generation runs in a background job of the dashboard server

On October 13, 2026 the owner asked for the report writer to run in the
background so it cannot be interrupted, after a genuine r6 report (`e1b02b5a`)
stopped at 40 of 89 sections.

## Context

Generate report and Retry report ran the controller inside the Streamlit script
run of the click. Any rerun of that session (a click anywhere, a reload, a
browser reconnect) raises at the next `st.*` call. The progress callback made
such a call after every accepted section, so the writer stopped there. The next
page render found the version still `generating` with the lock free and marked
it `interrupted`. Report `e1b02b5a` shows exactly this: section 40 was accepted
at 01:01:46, no request was made for section 41, and the version was marked
interrupted in the same second.

## Decision

- The button handler still does everything that must happen on the explicit
  click: it consumes the operation identity, freezes the source, loads local
  credentials and builds the controller. It then starts the controller's
  `generate` or `retry` in a background thread of the server process
  (`sovereign_agents/report_jobs.py`) and returns.
- The thread never calls Streamlit. Its progress callback stores the latest
  progress snapshot; pages read it. A fragment refreshes the progress panel every
  three seconds and reruns the page once when the job ends, selecting its
  version and showing its error, if any.
- Only one job runs per server process; every session that renders while it
  runs (a reload, another tab) sees it, and Generate and Retry stay disabled.
  Only the session that started a job adopts its version and error when it
  ends. The registry lives on `sys`, so Streamlit's re-import of project modules
  after a source edit does not lose a running job. The controller's
  exclusive file lock still refuses a concurrent action, including one from
  another process.
- Reruns, renders and reopening never start or repeat paid work: only the click
  starts a job, and operation identities still make a repeated click
  idempotent. Accounting, checkpoints and validation are unchanged.
- The thread is a daemon, so stopping the server is immediate. A version left
  `generating` that way is recovered as `interrupted` on reopen, as before, and
  Retry report resumes it.

## Consequences

The dashboard server, and the computer, must stay running until the report
finishes; the browser tab does not. Tests written for the previous synchronous
flow wait for the started job by default (`tests/conftest.py`); tests marked
`background_report_jobs` exercise the asynchronous behavior. The three tests of
mid-generation preemption were replaced by four tests: reruns, a new session
and a failure no longer stop or duplicate the writer, and a background retry
completes. An idle tab opened before the job started shows it at its next rerun.
