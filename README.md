# Sovereign Agents

Senior Research project investigating whether AI country agents make poor trade
decisions because of inaccurate forecasts, poor use of those forecasts, or both.

V1 is a local Python/Streamlit energy-trading world with four
autonomous LLM countries: China, United States, Russia, and Iran. It uses
synthetic importer/exporter profiles, separate country histories, and numerical
decision comparisons based on the same forecasts supplied to each agent.

## Current status

The application implements four separate controllers, bounded trade offers,
private interaction histories, atomic accounting, same-forecast decision
comparisons, early/late measurements, budget guards, resumable errors, and
durable offline replay. Routine tests use deterministic fakes.

Genuine OpenAI Luna inference was verified. The selected 12-round recording
increased mean energy fulfillment from 92.5% to 100% and reduced execution
forecast error from 0.368636 to 0.142171. All seven genuine development attempts
are retained and disclosed; this is a descriptive example, not evidence that
memory caused the improvement. Automated verification results are recorded in STATUS.

Open the [presentation recording](http://127.0.0.1:8501/?run=f6c8690719ac44ada9e7d11464db3d16)
after launching. See the [demonstration guide and evidence](docs/Sovereign_Agents_Demo_Evidence.md)
for the meeting walkthrough, attempt history and spending.

See [STATUS.md](STATUS.md) for progress and verification evidence.

## Setup and launch

Use Python 3.13 and [uv](https://docs.astral.sh/uv/). From the project folder:

```bash
uv sync --python 3.13
uv run streamlit run app.py
```

Open http://127.0.0.1:8501. New runs use genuine LLM inference for all four countries.
The dashboard starts ready for a live run and makes no paid requests on rendering.
You can also load a saved real-model recording. A recording link uses
`?run=<run_id>` and opens read-only replay. The application has no scripted mode;
deterministic fakes are confined to automated tests.

To enable live inference, copy `.env.example` to `.env` and set the application
OpenAI API key locally. Keep it out of chat and Git. Use model `gpt-6-luna`.
Allow paid inference, initialize a run, then advance.
Changing new-run settings does not relabel an existing run. The application
uses its own API credentials, separate from Codex login.

```bash
uv run python -m sovereign_agents --allow-paid --rounds 12
uv run python -m sovereign_agents --replay runs/traces/<run_id>.json
uv run python -m sovereign_agents --resume runs/traces/<run_id>.json --allow-paid
```

Executing a new or resumed episode requires `--allow-paid`; the CLI has no
scripted execution path. Replay remains API-free and accepts live-model recordings.
Resume requires the recording's original model and supported
observation version. It restores saved request limits and pricing, rejecting
incompatible provider settings rather than changing an episode mid-run.
Missing credentials leave live inference unavailable, with recorded replay still
available. The compatibility flag `--live` is accepted but no longer selects a mode.

## Following the agents

**Round activity** leads the dashboard. Choose a round, then a country in the
actual turn order. Each exchange shows the offer in energy and credits, the
initiator's recorded explanation, its execution forecast, the partner's recorded
accept/reject explanation, and the actual settlement. HOLD and failed requests
have explicit states. Live execution updates this panel during forecasting,
selection, response and settlement; no extra model requests are made for display.

Open **Forecasts and decision comparison** for every offer's forecast, payoff,
numerical reference and selection gap. **What informed this decision** shows
the recent interactions supplied to that country, plus exact observations and
model outputs. These are the model's short stated rationales, not access to its
private internal reasoning or a free-form diplomatic conversation.

Round navigation inspects the saved evidence without advancing the world or
calling the model. Country state, performance and history remain in the tabs
below; country-state balances refer to the latest checkpoint, while each exchange
shows the initiator's state at that turn.

After a code update, **Rerun** recovers an existing browser session from its saved
trace without model calls, preserving run data and spending. If recovery fails,
download the run JSON before initializing a new run or loading a recording.
Recovery refreshes both the controller and provider adapter using the run's saved
model settings; an interrupted run remains paused until **Retry failed stage**.

## Spending and recordings

The default total ceiling is $5, with a target below $2. The shared ledger is
`runs/budget.json`; traces are under `runs/traces/`. These local files are
ignored by Git. Reset creates a new attempt while preserving old traces and
spending. Keep the ledger when restarting or presenting: deleting it would
discard cost history.

Each paid request reserves a conservative bounded estimate before calling the
provider. Returned token usage reconciles that reservation; unknown usage
retains it and requires another reservation for retry. The SDK makes no
automatic retries. Monetary costs are estimates using published rates, not a
billing statement. The ledger locks across processes and refuses corrupted
or inconsistently configured state.

Errors identify the country and stage. Retry preserves completed stages;
earlier valid trades stay committed and an incomplete round is excluded from
window measurements. Keys never enter observations, exports or traces.
New runs allow 2,048 output tokens and bound input to 30,000 UTF-8 bytes including
schema and instructions. One automatic repair permits at most two requests per
stage; further retry requires an explicit action. Recorded runs retain their
original settings. Older traces remain replayable even if they cannot resume.

Provider integration follows the official [model documentation](https://developers.openai.com/api/docs/models/gpt-6-luna),
[Structured Outputs guide](https://developers.openai.com/api/docs/guides/structured-outputs)
and [pricing](https://developers.openai.com/api/docs/pricing).

## Verification

```bash
uv run pytest -q
uv run mypy sovereign_agents app.py
uv run ruff check sovereign_agents app.py tests
```

The tests exercise the public episode controller with injected fake model/SDK
responses, plus Streamlit rendering checks. They make no external requests.
The lock file records exact dependencies; development used Python 3.13.11,
Streamlit 1.65.0 and OpenAI Python 2.54.0. File locking currently requires a
POSIX host such as macOS or Linux.

## Reading the results

The numerical reference reuses the exact committed probabilities. It executes
no alternative trade. Selection gap can validly be zero. Forecast error scores
only actual initiated offers with completed outcomes, once each; empty windows
are unavailable, not perfect accuracy.

For 12 rounds, compare rounds 1–4 with 9–12. Both energy fulfillment and forecast
accuracy must improve strictly on unrounded means for the joint comparison to
be met. A complete genuine episode is required for the recorded-run target.
Keep all attempts; if selecting a presentation example, disclose the earliest
qualifying run and attempt count. A test run cannot satisfy genuine evidence.

## Project context

- [AGENTS.md](AGENTS.md): repository instructions and research safeguards.
- [Current v1 build brief](docs/Sovereign_Agents_V1_Autonomous_Build_Brief.md):
  autonomous trade rules, proposed fixtures, metrics, and implementation defaults.
- [Scope decision](docs/adr/0001-four-autonomous-countries.md): why v1 uses four
  autonomous countries instead of the original scripted-supplier arrangement.
- [Glossary](GLOSSARY.md): shared simulation and evaluation vocabulary.
- [Research proposal](docs/Sovereign_Agents_Project_Proposal.md) and
  [full context](docs/Sovereign_Agents_Full_Project_Context.md): broader research
  design and planning history.
- [Original demo brief](docs/Sovereign_Agents_First_Demo_Build_Brief.md): the
  preserved historical baseline, with a notice pointing to the revised design.

The original handoff ZIP is retained for context. The first-four-versus-last-four
comparison is descriptive; a favorable recorded example would not by itself
establish that memory caused improvement or validate real government behavior.
