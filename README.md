# Sovereign Agents

Senior Research project investigating whether AI country agents make poor trade
decisions because of inaccurate forecasts, poor use of those forecasts, or both.

Every new dashboard and CLI run uses the complete M4 world: synthetic food and
energy, domestic investment, bounded negotiation, private strategy notebooks
and changing conditions. China, United States, Russia and Iran have separate
observations and histories, initiate trade and respond autonomously. A numerical
reference uses each initiator's exact stored forecasts. **Changing** is the
initial conditions setting; **Stable** uses the same M4 features without external
events. Earlier recordings remain supported under their original rules.

## Current status

M4 includes configurable profiles/rosters and resource-specific quantity/price
grids, atomic trade, independent production/consumption, resource shortages,
equally weighted needs-met measurements, investment, negotiation, strategy
notebooks, versioned evidence and resumable errors.
Four logical country contexts share one stateless model adapter and one episode
controller; their observations and histories remain separate. Routine tests use
injected responses and make no paid requests. Genuine M4 Stable/Changing runs
and reports remain pending separate paid opt-in. The owner explicitly selected
M4 for all new runs without waiting for that evidence gate.

Genuine OpenAI Luna inference was verified for v1. Its selected 12-round recording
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

Open http://127.0.0.1:8501. New runs use genuine LLM inference for each configured country.
The dashboard starts with a configuration preview. It creates no active episode,
provider or spending ledger until explicit initialization, and rendering makes no
paid requests.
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
uv run python -m sovereign_agents --conditions stable --allow-paid --rounds 12
uv run python -m sovereign_agents --config /path/to/full-m4-config.json --allow-paid
uv run python -m sovereign_agents --replay runs/traces/<run_id>.json
uv run python -m sovereign_agents --resume runs/traces/<run_id>.json --allow-paid
```

Executing a new or resumed episode requires `--allow-paid`; the CLI has no
scripted execution path. Replay remains API-free and accepts live-model recordings.
Replay and dashboard inspection do not load `.env` or inspect `OPENAI_API_KEY`.
If recordings live outside the default `runs/` directory, provide the non-secret
directory explicitly when launching a fresh process, for example:

```bash
SOVEREIGN_RUNS_DIR=/path/to/runs uv run python -m sovereign_agents --replay /path/to/runs/traces/<run_id>.json
```

The dashboard checks local credentials only after an explicit initialize,
resume, **Generate report** or **Retry report** action. An existing live adapter
is retained for advance and retry; stale sessions remain paused until an explicit
action can rebuild that adapter.
Resume requires the recording's original model and supported
observation version. It restores saved request limits and pricing, rejecting
incompatible provider settings rather than changing an episode mid-run.
An interrupted model stage resumes paused with its completed outputs retained.
Use **Retry failed stage** in the dashboard; the opted-in CLI resume command
performs that retry explicitly. Unknown spending reservations remain retained.
Missing credentials leave live inference unavailable, with recorded replay still
available. The compatibility flag `--live` is accepted but no longer selects a mode.

## Economic configuration

New runs always use full M4 configuration version 8. Choose **Changing** or
**Stable** under **Conditions**, or upload a complete current M4 JSON
configuration. There is no milestone preset selector. The [M1](examples/m1-default.json),
[M2](examples/m2-default.json) and [M3](examples/m3-default.json) examples are
historical reference configurations. Earlier recordings are replayed or resumed
under their original rules.
The preview shows the roster, resource production/needs, reserves,
treasury and permitted grids. New-run controls cannot mutate an active episode;
Reset on a current M4 episode retains that episode's configuration. Earlier
recordings support replay and resume; start a fresh M4 episode with
**Initialize new run** rather than resetting a historical milestone.

The default economy uses quantities 1/3 and unit prices 2/4. Each country
initiates one single-resource BUY/SELL/HOLD per round; immediate responses preserve the
recipient's primary turn. Sellers retain the traded resource's current domestic
need. Trades conserve each resource and credits; only production and consumption
create/remove resources. There is no outside market, borrowing or credit income.
These are synthetic rules and profiles, not calibrated country statistics.

The CLI uses `--conditions stable|changing`, defaulting to `changing`, or
`--config` with a full current M4 configuration. Explicit `--rounds` and `--seed`
override a new configuration; omitted flags preserve imported values. Replay and
resume use their recorded configuration and reject new-run overrides. Configuration
errors fail before provider setup. The offer menu permits at most 64 offers before
actor-side feasibility filtering; it never trims a forecast vector to fit a request limit.

Domestic investment, introduced in M2 and included in M4, adds two primary
actions under explicit provisional synthetic rules:
12 credits buys +1 food or energy production per round. A purchase in round r
matures at the start of r+2, before production. The option shows its remaining
productive rounds; a late project can finish the episode pending with no
observed output. Investment costs are credit sinks. Current projects/capacity
are private to the country; public profiles retain initial production. Trade
forecasts and the immediate trade reference remain separate; an investment
choice has no trade selection-gap score.

Bounded negotiation, introduced in M3 and included in M4, uses a provisional
bilateral protocol. A selected trade carries one message of at most 280
characters. The recipient accepts,
rejects or counters once using another permitted quantity/price for the same
resource and participants. Only after a counter does the initiator give one
final accept/reject response. Messages cannot change engine terms or balances.
The dashboard shows the recorded conversation and original, counter and final
terms.

Trade forecasts target direct execution of the original offer. An accepted counter
can meet real needs while scoring as nonexecution of the original terms. The
selection gap compares the original menu and exact stored vector; it does not
measure the entire bargaining policy. Requests and both response phases retain
durable spending accounting and recoverable stage checkpoints.

The new scenarios and their report writers have API-free test evidence; genuine
M2/M3 recordings and reports remain pending. Investment reports describe purchases,
maturity and actual production separately from immediate trade gaps. Negotiation
reports retain original terms, messages, counteroffers and final transfers. See the local
[M2 specification](docs/Sovereign_Agents_M2_Spec.md) and
[M3 specification](docs/Sovereign_Agents_M3_Spec.md) for provisional assumptions
and the separate genuine-run completion gates.

## M4: conditions and private strategy notebooks

The **Conditions** setting chooses **Stable** or **Changing** inside the complete
M4 world. Changing is selected for new runs. Both settings retain investment,
bounded negotiation and all notebook stages. The genuine M4 demonstration gate
tracks evidence separately from the startup setting.

Each country retains its last six actual observed interactions and its own
notebook of beliefs, plans and uncertainties, limited to 200 words and 12
observable evidence references. Its model revises after a completed exchange,
after its own investment purchase, and after its own round-end consumption and
shortages. HOLD creates no immediate interaction update. The notebook is supplied
to every economic decision and remains nonbinding; model weights stay fixed.

Economic effects are committed before notebook requests. A failed revision pauses
the episode while preserving settlement, consumption and accepted earlier
revisions. **Retry failed stage** resumes only missing work. The dashboard
separates completed economic rounds from notebook progress; final-round economics
alone do not make an episode complete. Replay never calls the model.

Stable runs have no external events. A default changing 12-round episode freezes
one to three randomly drawn events in distinct rounds 5–9. Events can change one
country's underlying production, domestic need or reserve preference. Investment
capacity is additive and survives production shocks. Each affected country sees
only its own notice; seeds, future schedules and sampling details are researcher
evidence. Initial public country profiles remain initial profiles.

The event RNG is separate from turn order. Leave the event seed blank for a fresh
new episode, or enter an integer to reuse a schedule. Reset preserves an explicit
reuse choice and otherwise draws a fresh seed; failed-stage retry always retains
the saved schedule. Short changing episodes require explicit bounds and event
counts that fit their rounds.

```bash
uv run python -m sovereign_agents --conditions stable --rounds 12 --seed 42 --allow-paid
uv run python -m sovereign_agents --conditions changing --rounds 12 --seed 42 --allow-paid
uv run python -m sovereign_agents --conditions changing --event-seed 18 --allow-paid
```

M4 values up to two surplus units with the country's current own reserve weight:
`V(stock) = weight * min(2, max(stock - current_need, 0))`. Executed trades add
the change in this value to the existing immediate payoff. Rejections and HOLD
have zero incremental payoff. These preferences do not impose another stock
floor or move assets. Forecasts still target execution of original terms; final
counteroffer settlements, physical needs and selection gaps remain separate.

The researcher dashboard shows realized events, underlying and purchased
production, notebook revisions and the notebook used for each decision. Early/
late and event-relative diagnostics show exact rounds, sample counts, unavailable
scores and overlapping windows. Needs-met denominators use actual changed needs.
Matched stable/changing comparisons require matching initial economics, turn
settings and recorded round order. These are descriptive comparisons, without
causal claims about notebooks or a fixed welfare ranking across preference changes.

The current M4 configuration, trace and action version is 8, with observation
version 9 and prompt `m4-full-notebooks-2026-10-11`. Older evidence retains its
original contracts:

| M4 source capability | Configuration / trace / action | Observation | Prompt |
|---|---|---|---|
| Stable economic baseline | 5 | 6 | `m4-stable-2026-10-11` |
| Seeded conditions | 6 | 7 | `m4-changing-2026-10-11` |
| Interaction notebooks | 7 | 8 | `m4-notebooks-2026-10-11` |
| Interaction and domestic feedback notebooks | 8 | 9 | `m4-full-notebooks-2026-10-11` |

All new-run entry points require full version 8. Recorded viewing, replay and
resume preserve their declared version, including v1–M3 and M4 versions 5–7.
Versions 5–7 never acquire round-end feedback during replay or resume.

## Following the agents

**Round activity** leads the dashboard. Choose a round, then a country in the
actual turn order. Each exchange shows the resource, quantity, unit price and payment, the
initiator's recorded explanation, its execution forecast, the partner's recorded
accept/reject explanation, and the actual settlement. HOLD and failed requests
have explicit states. Live execution updates this panel during forecasting,
selection, response and settlement; no extra model requests are made for display.

Open **Forecasts and decision comparison** for every offer's forecast, payoff,
numerical reference and selection gap. **What informed this decision** shows
the recent interactions supplied to that country, plus exact observations and
model outputs. These are the model's short stated rationales, not access to its
private internal reasoning. M3 also presents bounded bilateral messages, which
are recorded participant statements rather than engine instructions.

Round navigation inspects the saved evidence without advancing the world or
calling the model. Country state, performance and history remain in the tabs
below; country-state balances refer to the latest checkpoint, while each exchange
shows the initiator's state at that turn.

After a code update, **Rerun** recovers an existing browser session from its saved
trace without model calls, preserving run data and spending. If recovery fails,
download the run JSON before initializing a new run or loading a recording.
Recovery refreshes both the controller and provider adapter using the run's saved
model settings; an interrupted run remains paused until **Retry failed stage**.

## Reporting

For a completed or stopped recorded real-model v1, M1, M2, M3 or M4 episode, enable
**Allow paid report generation with uncapped spending**, then choose
**Generate report**. **Prepare factual preview** is optional if you want to
inspect the evidence first. Generation validates and freezes the current source
before inference, reusing a verified preview of the same bytes when available.
The writer uses separate stateless OpenAI `gpt-6-luna` requests; reporting leaves
country observations, choices, history and world state unchanged.

Estimates, factual inspection, ordinary rendering, saved reopening and exports
make no model calls and require no credentials. Estimates do not save a source
or report version. Paid generation and retry check local application credentials
only after the explicit action. Completing or loading an episode never generates
a report automatically.

Each English report layers an overview, chronological round summaries and turn
details, outcomes, limitations and a technical appendix. It covers every recorded
primary turn and incoming response, including HOLD and rejection. Official facts
and scores come from the engine and evaluator. Recorded country explanations and
writer interpretations have separate labels; coverage, citation and numeric
checks cannot prove every interpretation. Review the prose before presenting it.

M4 reports retain scenario events, actual needs and reserve priorities,
underlying production and investment gains, and every triggered notebook stage
in chronological order. Notebook text is a country belief or plan. Its cited
evidence resolves to that country's recorded observations, including retained
older references; it is separate from researcher-only engine facts. Reports
include exact event windows, sample counts, unavailable comparisons and
overlapping events without making causal claims. Historical M4 contracts 5–7
keep their recorded rules; full M4 uses contract 8.

Source completion and reporting completion are separate. A successfully written
partial report describes the recorded portion and stopping point; it does not
claim that the episode completed. A later final report keeps its own frozen
source and version, preserving the earlier partial account. Reporting versions
and evidence are retained under `runs/reports/`; **Generate another report**
creates a new version and keeps earlier successes.

Full M4 records economic completion and notebook-feedback completion separately.
If final-round consumption succeeds and notebook feedback fails, the source is
still partial. Generate its report while stopped, then resume only the missing
feedback and generate a separate final report. Neither operation rewrites the
earlier frozen source.

Long reports use bounded sections without truncating recorded turns. Accepted
narration is saved before the next request, and the dashboard shows accepted
progress and remaining work. Each Generate or explicit Retry invocation permits
at most one automatic output repair across all sections. Provider refusal,
incomplete output and transport failure stop for explicit recovery. Unsupported
recordings or evidence that cannot fit a bounded section reject before spending.
New reports use a 250,000-byte request bound, including instructions, schema and
the repair preflight. New M4 reports use generation plan 2, which keeps synthesis
references limited to the coverage supplied in that request. Turn details,
factual tables and offline evidence remain complete. Saved plan-1 reports retain
their original plan and can resume unfinished sections. Other milestone reports
retain plan 1. Saved versions retain their recorded limits. The dashboard shows
a safe limit diagnostic when a whole evidence section cannot fit; it does
not discard evidence or send a paid request.

Open a failed or interrupted saved version and choose **Retry report** with
paid opt-in to resume only unfinished work using its frozen source and saved
settings. Accepted sections, attempts and reservations remain retained. Busy
actions, duplicate clicks and reruns cannot dispatch another request. After a
retry fails, **Retry again** explicitly rearms the control and requires fresh
opt-in. Reopening an interrupted report never sends a replacement request, and
report recovery never retries a country action or advances the simulation.

Simulation and reporting share one uncapped spending ledger. Finite estimates
appear before paid generation; repairs and manual retries use the same ledger.
Known usage is reconciled, while unknown usage remains reserved across recovery,
reset and restart. Every new dispatch needs a new reservation.

M4 factual and report views show evidence and round indexes; select a single
detail to inspect its full payload. **Download authoritative facts (JSON)**
retains the complete facts. This keeps long reports responsive without hiding
their evidence.

Open a saved generated version, choose **Prepare offline report downloads**,
then download its **HTML report package** or
**Markdown report package**. Extract the whole ZIP, then open `report.html` or
`report.md`; citations resolve to readable local evidence excerpts. Each package
also contains the exact frozen recording, canonical narration, authoritative
facts and a SHA-256 manifest. HTML navigation and expandable details need no
dashboard, internet or external assets. Both formats preserve the same saved
version even if its original recording later advances.

Completed report artifacts have a separate integrity seal under
`runs/reports/seals/`. A missing or mismatched seal or frozen source fails visibly
without regeneration. Restore the original files to read that version; an older
unsealed development report is not automatically trusted or resealed. These
checks detect corruption, not malicious edits coordinated across every checksum.

Genuine writer inference has not been run for R1 or M2/M3/M4. Routine reporting
checks use injected, test-only narrators. M4 still requires a genuine twelve-round
Stable/Changing pair, a genuine report for each, and offline export/replay checks
after separate paid opt-in. Older genuine gates remain separate. Simulated
verification does not satisfy these gates or establish a research finding.

## Spending and recordings

The October 11 [M4 design agreement](docs/Sovereign_Agents_M4_Design.md#final-spending-revision)
removed the $5 hard ceiling. Application spending is now uncapped, with explicit
paid controls and durable accounting. There is no numeric remaining allowance.
The former `SOVEREIGN_BUDGET_USD` value does not restore the old limit.

The shared ledger is `runs/budget.json`; traces are under `runs/traces/`. These
local files are ignored by Git. An explicit paid initialization/recovery adopts
the new policy atomically in an existing ledger, retaining entries, reservations
and its historical policy. Read-only viewing never migrates a ledger. Old
recordings keep their original numeric ceiling as a recorded setting. Reset
creates a new attempt while preserving old traces and spending. Keep the ledger
when restarting or presenting: deleting it would discard cost history.

Trace exports and checkpoints use compact JSON. Import, replay and durable
storage share a 25 MB UTF-8 limit; file readers allocate at most that limit plus
one byte. A rejected oversized save preserves the prior checkpoint. Very long
configurations can reach this storage limit; the verified demonstration uses
twelve rounds. Reset also clears any old recording link, so refreshing cannot
reopen the pre-reset recording.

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
schema and instructions. Each stage invocation permits one output repair and one
automatic retry for an eligible transient connection, timeout, rate-limit,
conflict or server failure: at most three dispatches in total. Each dispatch is
recorded and reserved separately. Quota, authentication, permission and invalid
request errors stop for local correction. A valid server retry delay above ten
seconds stops for explicit recovery instead of retrying early. Further retry
requires an explicit action with fresh bounded allowances. Recorded runs retain their
original settings. Older traces remain replayable even if they cannot resume.

Provider integration follows the official [model documentation](https://developers.openai.com/api/docs/models/gpt-6-luna),
[Structured Outputs guide](https://developers.openai.com/api/docs/guides/structured-outputs)
and [pricing](https://developers.openai.com/api/docs/pricing).
The application retry policy follows the official
[rate-limit recovery guidance](https://developers.openai.com/api/docs/guides/rate-limits#retrying-with-exponential-backoff).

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

For 12 rounds, compare rounds 1–4 with 9–12. M1 reports food and energy fulfillment
separately and averages the two fractions equally into overall needs met. Its
joint comparison requires strictly higher overall needs met and strictly lower
pooled forecast error on unrounded means. V1 retains its original energy-only
comparison. Report counts and resource breakdowns; neither definition proves
causal learning or is a requirement that model behavior be favorable.
A complete genuine episode is required for genuine recorded evidence.
Keep all attempts; if selecting a presentation example, disclose the earliest
qualifying run and attempt count. A test run cannot satisfy genuine evidence.

## Project context

- [M1 economic specification](docs/Sovereign_Agents_M1_Spec.md), published as
  [issue #2](https://github.com/Meirzhan05/sovereign-agents/issues/2): the next
  food-and-energy capability, explicit rules and verification requirements.
  Implemented with API-free verification; genuine M1 inference remains pending.
- [Broader-version milestones](docs/Sovereign_Agents_Milestones.md): the completed
  foundation, eight capability milestones, dependencies and completion gates,
  plus optional conflict and advanced-learning extensions.
- [Broader project vision](docs/Sovereign_Agents_Broader_Vision.md): the full
  country-simulation ambition, developed economic architecture, research design
  and unresolved choices, with v1 settings kept in their original scope.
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
