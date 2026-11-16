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
The dashboard opens with no active episode, provider or spending ledger until
explicit initialization, and rendering makes no paid requests. Rounds, seeds and
condition-event bounds sit under **Advanced settings** in the sidebar.
You can also load a saved real-model recording. A recording link uses
`?run=<run_id>` and opens read-only replay. The application has no scripted mode;
deterministic fakes are confined to automated tests.

To enable live inference, copy `.env.example` to `.env` and set the application
OpenAI API key locally. Keep it out of chat and Git. Use model `gpt-6-luna`.
Choose **Initialize new run**, then **Run remaining rounds**; each click is the
explicit paid action (there is no separate opt-in checkbox, see
[ADR 0024](docs/adr/0024-dashboard-action-is-the-paid-opt-in.md)). The sidebar
shows only the controls that apply to the open run; Reset, Download run JSON and
Close run are under **More actions**.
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
The runs directory comes from `SOVEREIGN_RUNS_DIR` in the process environment,
else that single key in the repository's `.env` (read without loading
credentials), else `runs/`. A relative value resolves against the repository
root, so the dashboard and CLI share one ledger regardless of the launch
directory. To use another directory for one process, set it explicitly, for example:

```bash
SOVEREIGN_RUNS_DIR=/path/to/runs uv run python -m sovereign_agents --replay /path/to/runs/traces/<run_id>.json
```

The dashboard checks local credentials only after an explicit initialize,
resume, **Generate report** or **Retry report** action. An existing live adapter
is retained for advance and retry; stale sessions remain paused until an explicit
action can rebuild that adapter.
Resume requires the recording's original model and supported
observation version. The dashboard and CLI remove saved country input and output
caps for future requests, recording each transition without rewriting earlier
requests. Other saved transport settings and pricing retain their recorded values;
incompatible provider settings are rejected.
An interrupted model stage resumes paused with its completed outputs retained.
Use **Retry failed stage** in the dashboard; the opted-in CLI resume command
performs that retry explicitly. Unknown spending reservations remain retained.
Missing credentials leave live inference unavailable, with recorded replay still
available. The compatibility flag `--live` is accepted but no longer selects a mode.

Only one writer may drive a run at a time: dashboard sessions, servers and the
CLI take a per-run lock (`runs/traces/.<run_id>.lock`, released automatically if
the holder exits). Resuming an exported or older copy of a run whose saved trace
already has more requests is refused rather than overwriting that evidence.
Run controls are disabled while an action works. If a running round is still
interrupted (for example by Streamlit's **Stop** or a closed tab), the run keeps
a valid checkpoint and becomes a retryable interruption; **Retry failed stage**
or **Resume interrupted run** continues it without repeating completed requests.
See ADRs [0015](docs/adr/0015-record-interruptions-and-bound-checkpoints.md) and
[0018](docs/adr/0018-serialize-run-writers-and-refuse-stale-copies.md).

### Self-hosted Olmo 3 (vLLM)

Runs can also use Olmo 3 7B Instruct served by vLLM on the Stetson server
([ADR 0031](docs/adr/0031-olmo-3-base-commodities-and-world-market.md);
server setup in [docs/setup/stetson-olmo-serving.md](docs/setup/stetson-olmo-serving.md)).
Start the model server, then forward its port from this machine (connect to the
Stetson VPN first when off campus):

```bash
ssh -N -L 18473:127.0.0.1:18473 <user>@<server>
```

In `.env`, set `LOCAL_MODEL_API_KEY` to the key created on the server
(`~/.olmo_api_key`); the other `LOCAL_MODEL_*` values in `.env.example` are
the defaults. Then:

```bash
uv run python -m sovereign_agents --provider vllm --allow-local-model --rounds 12
uv run python -m sovereign_agents --resume runs/traces/<run_id>.json --allow-local-model
```

The self-hosted model has no per-token price. It needs its own explicit opt-in,
`--allow-local-model` (`--allow-paid` is refused for it), and every request
still gets a zero-cost entry in its own ledger, `runs/self-hosted-ledger.json`;
the shared paid ledger `runs/budget.json` never receives those entries. Each
recording names the provider (`vllm`), model, model revision, sampling settings
and any per-country served models, and each dispatched request records the model
name and server fingerprint the server returned. vLLM does not report which
revision it loaded, so the recorded revision is the `LOCAL_MODEL_REVISION`
setting and is labeled as such; when `LOCAL_MODEL_ID` names another model,
`LOCAL_MODEL_REVISION` is required. Resume uses the recorded provider, but the
server address always comes from `LOCAL_MODEL_BASE_URL` (default
`http://127.0.0.1:18473/v1`): a recording's address is provenance only and never
receives the key. Requests use Chat Completions with a JSON-schema
`response_format`, which vLLM enforces during generation. To give each country
its own fine-tuned adapter, start the server with
[`start-olmo-adapters.sh`](docs/setup/start-olmo-adapters.sh) and set
`LOCAL_MODEL_COUNTRY_MODELS` in `.env` (see `.env.example`); countries left out
use the base model. `uv run python -m probes.adapter_json_check BASE_TRACE ADAPTER_TRACE`
compares first-try validity and repairs between a base-model run and an adapter
run with the same seeds, reading the traces only. For now, new Olmo runs
start from the CLI; the dashboard replays and resumes them but starts new runs
on OpenAI only.

#### Knowledge-cutoff probes (Milestone 3)

With the server and tunnel up, the `probes` package checks what the served model
knows about dates (holdout plan, Sections 3.3 step 6 and 3.6). Each command
writes a JSON record under `~/sovereign-agents-data/probes/` (override with
`SOVEREIGN_DATA_DIR`), outside git:

```bash
uv run python -m probes.date_awareness
```

```bash
uv run python -m probes.cutoff fetch
```

```bash
uv run python -m probes.cutoff score
```

`date_awareness` asks the four "most recent event" questions once at temperature
0 and 10 times at the simulation's sampling settings; `--summarize RECORD.json`
reprints a saved record's summary. `cutoff fetch` saves Wikipedia's monthly
Current events pages (January 2023 to September 2026 by default;
`--start`/`--end` change it) with the revision of every transcluded daily page,
the retrieval time and a hash, and never refetches a saved month. `cutoff score`
checks each snapshot's hash, then computes the model's perplexity on 16 evenly
spaced chunks of each month's event text (`--chunks all` scores every chunk),
one batched request per month. The model, revision and client come from the
same `LOCAL_MODEL_*` settings as simulation runs. A run that fails still writes
what it completed, marked `failed`. Results cited in the plan are copied to
`docs/research/probe-results/`.

The event probes (plan 3.6) use the probe set in
`docs/research/probe-set/probe-set-v1.json`, readable as `REVIEW.md` beside it:

```bash
uv run python -m probes.probe_set validate
```

```bash
uv run python -m probes.events
```

`probes.events` refuses a set that is not frozen. Freezing is the owner's step
(`python -m probes.probe_set freeze --approved-by NAME`); it stamps the date and
a hash of the content, which every probe record cites, and any later edit makes
the set invalid. `python -m probes.probe_set review` regenerates `REVIEW.md`.

The training-data checks (plan 3.3 and 3.4): `python -m probes.posttraining
download` and `scan` find candidate rows in the three Dolci post-training sets,
and `probes/pretraining_scan.py` is a self-contained script for the Stetson
server that streams the Dolma 3 pretraining shards and counts documents per
crawl month (`--mode date`) or also scans for the holdout phrases in
`docs/research/probe-set/phrases-v1.json` (`--mode full`). Its results resume:
a shard that already has a result is not scanned again.

#### Real-world trade tables (Milestone 5)

The `tradeflows` package builds monthly trade flows from official sources (first
slice: crude oil among China, Russia and the US, 2024). No key and no model server
are needed; raw snapshots and the built table go under `~/sovereign-agents-data/`:

```bash
uv run python -m tradeflows.download
```

```bash
uv run python -m tradeflows.build
```

Rules, columns and the snapshot layout: `tradeflows/README.md`. Sources and gaps:
`docs/research/m5-crude-slice-sources.md`.

## Economic configuration

New runs use full M4 configuration version 8 by default. Choose **Changing** or
**Stable** under **Conditions**, or upload a complete current M4 JSON
configuration. Versions 9 and 10 (below) are selectable under **Advanced settings →
World** or with `--config-version 9` or `10`; making either the default is an owner decision.
Version 11, the real-data world, is selectable the same way but needs a world-inputs
file (see "Version 11" below). There is no milestone preset selector. The [M1](examples/m1-default.json),
[M2](examples/m2-default.json) and [M3](examples/m3-default.json) examples are
historical reference configurations. Earlier recordings are replayed or resumed
under their original rules.
New-run controls cannot mutate an active episode;
Reset on a current M4 episode retains that episode's configuration. Earlier
recordings support replay and resume; start a fresh M4 episode with
**Initialize new run** rather than resetting a historical milestone.

The default economy uses quantities 1/3 and unit prices 2/4. Each country
initiates one single-resource BUY/SELL/HOLD per round (versions 1-9; version 10
has commodity phases, below); immediate responses preserve the
recipient's primary turn. Sellers retain the traded resource's current domestic
need. Trades conserve each resource and credits; only production and consumption
create/remove resources (version 9 adds round-end storage discard as a third,
explicitly recorded sink). There is no outside market, borrowing or credit income.
These are synthetic rules and profiles, not calibrated country statistics.

The CLI uses `--conditions stable|changing`, defaulting to `changing`, and
`--config-version 8|9|10|11`, defaulting to 8, or `--config` with a full current M4
configuration (version 8, 9 or 10, or a version 11 configuration written from a
world-inputs file). Explicit `--rounds` and `--seed`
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

Countries must write a nonempty message to their trading partner with each offer,
initial response and final counter-response. Whitespace-only text is invalid.
The existing single repair attempt asks the model to supply the missing message;
a second invalid response pauses the saved stage. HOLD and domestic investments
use an empty message because they involve no counterpart. Private decision
explanations are not substituted for spoken messages.

Earlier recordings retain their original text, including empty messages.
New runs require speaking from their first request; dashboard and CLI recovery
record the boundary where future requests adopt this requirement. Replaying or
rendering a run makes no request to fill old blanks. See
[the speaking decision](docs/adr/0009-require-bilateral-trade-messages.md).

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
| Real-shaped world with storage capacity (selectable) | 9 | 10 | `m4-world-2026-10-26` |
| Version 9 world with commodity phases (selectable) | 10 | 11 | `m4-phases-2026-11-05` |

New-run entry points default to version 8 and accept the selectable versions 9 and 10.

### Version 9: real-shaped world with storage capacity

Version 9 is version 8 in a different world (ADRs
[0032](docs/adr/0032-unbalance-the-synthetic-world.md) and
[0033](docs/adr/0033-limit-storage-with-capacity.md), rules identifier
`real-shaped-storage-2026-10-26`). The fixture uses real-shaped roles: Russia
exports grain, China and Iran import food, China imports energy, and the United
States is energy self-sufficient. World food is 2 units short (19 made, 21
needed) and world energy 2 in surplus (22 / 20); China's energy gap of 5 exceeds
the largest trade. Starting stock is 0. China starts with 450 credits, enough
to buy its whole shortfall at the top price for 12 rounds (432); the United
States, Russia and Iran keep 150/100/100. At round end, after consumption, stock
above 3 × current need is discarded and recorded as `discarded` in the round
outcome, an explicit sink next to consumption. Each country sees its own
capacity, one sentence of storage rule text and, in round-end feedback, its own
discarded units. The observation notice says the quantities are simplified
synthetic values while the countries are real (rulebook proposal E1). Metrics
add an **upper bound on needs met**, `min(1, (world production + world opening
stock) / world need)` per round and resource, so needs met is compared with that
bound rather than 100%. The bound ignores the trading rules (one offer per
country per round, 1- or 3-unit trades, sellers keep their own need), so it may
not be reachable.

```bash
uv run python -m sovereign_agents --config-version 9 --conditions stable --rounds 12 --allow-paid
```

### Version 10: commodity phases (ADR 0040)

Version 10 is version 9 with more than one action per round
([ADR 0040](docs/adr/0040-more-than-one-action-per-round.md), Option 2b,
`action_policy: "commodity_phases"`). A round runs one phase per commodity, in a
seeded order rotated each round, then a domestic phase. In a commodity phase
countries take slots in passes in a balanced rotating country order; a country
that makes an offer gets another slot in the next pass and HOLD ends its phase,
with at most one offer per partner per commodity per round. After a settled
trade with a partner in a commodity, neither may start an opposite-side trade
with the other in that commodity that round. Each slot forecasts and selects
only that commodity's trades; the domestic slot chooses an investment or HOLD
with no forecast. Slots with only HOLD are skipped without a request. Commodity
slots show the last six interactions in that commodity plus the country's own
earlier interactions that round; notebooks are revised once per participant at
each phase end and at round end. The selection gap is the commodity-slot gap, a
recorded deviation not comparable with versions 1-9.

```bash
uv run python -m sovereign_agents --config-version 10 --conditions stable --rounds 12 --allow-paid
```

A version 10 run sends about four times as many requests per round as version
9 and its recordings are correspondingly larger (see `STATUS.md`).

### Version 11: the real-data world (ADRs 0041–0045)

Version 11 trades crude oil, LNG, pipeline gas, soybeans and wheat in real units at
five price points around the previous month's world price, adds a passive world
market with an access table, takes each month's needs and exportable supply from
published series, shows public event texts and applies storage capacities. A new
run is built from one **world-inputs file**; it has one round per month of the
file's window and no random events. Check a file for free first:

```bash
uv run python -m sovereign_agents.world_loader FILE
```

Then start a run (the paid opt-in is `--allow-paid`; the file can also be named by
`SOVEREIGN_WORLD_INPUTS` with `--config-version 11`):

```bash
uv run python -m sovereign_agents --world-inputs FILE --allow-paid
```

The CLI prints the file's summary, the data notice the countries see and the
number of provisional values before any credential check or request. In the
dashboard choose **Advanced settings → World → Real-data world from a world-inputs
file (version 11)** and enter the file's path (default: `SOVEREIGN_WORLD_INPUTS`);
the notice and the provisional count appear before **Initialize new run**, which
stays the paid opt-in. A holdout window is refused while any value is provisional,
any stand-in is used, the gas factor is provisional or its event texts are not
frozen; the refusal names the reasons. `--rounds` and changing conditions do not
apply.

Replay shows each round in real units: the band's price points, the commodity
phases, the world-market step, the access rules in force with the duties paid,
needs, storage capacities and discarded stock. The **Report** tab shows the
version 11 report instead of the AI-written report: selection gaps per commodity
in $ million, the unit-free pooled share, needs met, world-market purchases, sales
and duties, bilateral trades and storage discards, with Markdown and JSON
downloads. It is built from the recording alone and never pooled with earlier
versions. From the command line:

```bash
uv run python -m sovereign_agents.report_v11 TRACE --markdown report.md
```

`--replay` of a version 11 recording also prints this report.

Recorded viewing, replay and resume preserve their declared version, including v1–M3 and M4 versions 5–7.
Versions 5–7 never acquire round-end feedback during replay or resume.

## Following the agents

The dashboard has a start page and four views of an open run. Each view renders
only while it is open, so reading one never pays for the others, and none of
them makes a model request.

**Start page** (no run open). A short explanation of the experiment and of the
four steps of every turn (forecast, choose, reply, settle), then the saved
recordings, newest first. Each shows when it started, its conditions, rounds,
status (complete, unfinished, or stopped on an error) and its first-four →
last-four needs met and forecast error once both windows are finished; **Open**
loads it read-only. **What a new run starts with** previews the settings
**Initialize new run** will use; **Saved reports** reopens generated reports.

With a run open, a header shows the round, run status and which country holds
the floor (forecasting, choosing, replying or revising its notebook). A strip
lists each country's credits, stock against need, last-round shortages and
last move. Below it are the views:

- **Watch** — one button per round; ◆ marks a round in which a country's
  conditions changed. The **trade map** draws every offer (animated arrows are
  engine-settled transfers in the direction goods moved; dotted lines are
  rejections or failed deals). The **conversation feed** lists each turn: the
  offer with its forecast, the partner's accept/reject/counter with message and
  stated reason, the engine's settlement, condition changes, round-end shortages
  and private notebook updates. Each trade turn ends with two checks from the
  recording: the committed forecast against whether the original offer went
  through, and whether the choice was the best option by the country's own
  forecasts (gaps below 0.005 are near-ties, not worse picks). **Look inside a
  turn** opens one country's notebook at that point, its options and forecasts
  with the numerical reference and gap, and the exact observation and model
  outputs. Stated reasons are recorded explanations, not private internal
  reasoning. During live execution the header and feed redraw as each request
  finishes, with a typing indicator for the country being waited on.
- **Results** — the agreed comparison first: whether both needs met and
  forecast error improved from the first four rounds to the last four, with
  each measure and the count of choices that matched the country's own best
  option (near-ties count, as in Watch). A window shows values only once its
  four rounds are complete. Then the research question in two halves: forecast
  error per round ("were the forecasts right?") and the per-round choice gap
  over completed rounds ("did they act on their own forecasts?"), needs met per
  round, a by-country table, all measures
  side by side, and the before/after comparison around each condition change.
  Charts shade the two comparison windows and mark condition changes.
- **Report** — the AI report writer. **Generate report** writes a
  plain-language report (a paid request on click). Saved reports reopen
  offline.
- **Audit** — run details (source, seed, configured model and the model IDs the
  provider returned on successful requests), current country state and
  investments, every turn, what each country remembered and its latest exact
  observation, notebook versions with diffs, and every recorded attempt with
  its recording version and how a presentation example is selected.

The sidebar holds **This run** (only the controls that apply; Reset, Download
run JSON and Close run under **More actions**), **Recordings** and **New run**
(rounds, seeds and condition-event bounds under **Advanced settings**).

After a code update, **Rerun** recovers an existing browser session from its saved
trace without model calls, preserving run data and spending. If recovery fails,
download the run JSON before initializing a new run or loading a recording.
Recovery refreshes both the controller and provider adapter using the run's saved
model settings; an interrupted run remains paused until **Retry failed stage**.

## Reporting

For a completed or stopped recorded real-model v1, M1, M2, M3 or M4 episode,
choose **Generate report**; the click is the explicit paid action and the only
report step ([ADR 0029](docs/adr/0029-report-writer-has-one-generate-action.md)).
Generation validates and freezes the current source and builds its facts
before inference, reusing a verified preparation of the same bytes when
available; clicking without credentials saves nothing. The report shows the
first-four versus final-four within-run comparison and the metric definitions
beside the writer's prose. **Inspect frozen evidence** shows the source
SHA-256 and resolves a cited evidence reference against the frozen recording.
The writer uses separate stateless OpenAI `gpt-6-luna` requests; reporting leaves
country observations, choices, history and world state unchanged.

Generate report and Retry report run in the background of the dashboard server
([ADR 0027](docs/adr/0027-background-report-writer.md)). Clicking elsewhere,
reloading or closing the tab no longer stops the writer; the Report view (or
Saved reports on the start page) shows its progress, refreshing every few
seconds (an idle tab opened earlier shows it after its next click or reload). Only one report action runs at a time.
Keep the dashboard server (and the computer) running until it finishes; if the
server stops, the version reopens as interrupted and **Retry report** continues
from the next unfinished section.

Estimates, ordinary rendering, saved reopening and exports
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
one automatic output repair per section; a section's second invalid output stops
the invocation ([ADR 0025](docs/adr/0025-one-automatic-repair-per-report-section.md)).
The estimate's maximum, and the Retry estimate for unfinished sections, include
that repair for every section. Provider refusal,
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

Open a failed or interrupted saved version and choose **Retry report** to resume
only unfinished work using its frozen source and saved
settings. Accepted sections, attempts and reservations remain retained. Busy
actions, duplicate clicks and reruns cannot dispatch another request. After a
retry fails, **Retry again** explicitly rearms the control. Reopening an interrupted report never sends a replacement request, and
report recovery never retries a country action or advances the simulation.

Simulation and reporting share one uncapped spending ledger. Finite estimates
appear before paid generation; repairs and manual retries use the same ledger.
Known usage is reconciled, while unknown usage remains reserved across recovery,
reset and restart. Every new dispatch needs a new reservation.

M4 report views show evidence and round indexes; select a single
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

New report generations use the r6 writer prompt (`low` reasoning effort;
number-only claims per [ADR 0022](docs/adr/0022-number-only-report-claims.md);
alias normalization and citation canonicalization per ADR 0023; r6 adds that a
number written inside recorded text is never a numeric claim, ADR 0025). Saved
versions are retried with their recorded prompt. Under schema 5, round-record or
official-fact items placed in front of a chronology section's planned items are
dropped when exactly the plan remains ([ADR 0026](docs/adr/0026-drop-prepended-chronology-context-items.md)). Numeric claims cite paths in
the evidence packet the writer actually received, with a small documented float
tolerance ([ADR 0012](docs/adr/0012-packet-relative-report-numeric-claims.md)).
The packet shows short per-packet reference aliases (such as `#/turns/0`)
instead of 64-character digests, which the writer copied unreliably; the
application maps them back to canonical references and still rejects unknown,
missing, duplicate or reordered references
([ADR 0020](docs/adr/0020-short-report-reference-aliases.md)).
New and rewritten report versions store digests of re-derivable facts and section
packets instead of copies, so a twelve-round report stays far below the 25 MB
limit; a size preflight runs before any paid section, and a valid paid section
retained across a crash is accepted on retry instead of being paid for again
([ADR 0016](docs/adr/0016-report-versions-reference-frozen-evidence.md)).
Offline packages verify by rebuilding every rendered file byte for byte
([ADR 0013](docs/adr/0013-verify-export-packages-by-rebuild.md)). Saved r1
versions keep their recorded prompt and settings for retry.

A genuine M4 report completed on October 12 (prompt r5 with `low` reasoning
effort, [ADR 0023](docs/adr/0023-r5-report-writer-effort-and-alias-normalization.md)):
94/94 sections after explicit retries, with all rejected attempts retained and
offline packages verified (see `STATUS.md`). Report checks are mechanical —
citations and numeric claims — so generated prose still needs human review.
Genuine writer inference has not been run for R1 or M2/M3. Routine reporting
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
When Responses supplies one explicit final-answer message, the country adapter
parses its text without joining intermediate commentary into the JSON. Multiple
final messages, invalid final-message metadata and unfinished final messages
remain failures; unphased responses still require one complete JSON object.
Rejected API requests retain only validated HTTP status and known error codes,
types and parameter names, with derived recovery guidance. When a specific code
is absent, recognized error wording becomes a fixed classification, labeled as
wording rather than a confirmed cause. Raw provider error messages, request
bodies and headers are excluded. Historical failures without these diagnostics
remain replayable. Notebook replay validates the full run's
retry total before calculating the filtered economic-stage retry count.
New country requests have no application input-size or output-token cap. Full
allowlisted observations, schemas and instructions are sent without truncation.
New report requests also omit the output-token cap; report evidence retains its
separate 250,000-byte input planning bound. Country spending reservations use
the provider's documented native input and output capacities only for accounting,
then reconcile to actual usage. Estimates apply published long-context rates
when total input exceeds 272,000 tokens. Native provider limits still apply.
Saved country runs resume with both application caps removed for future requests,
retaining original metadata, completed requests and separate recorded settings
transitions. Historical report versions retain their saved settings.
Incomplete responses pause the saved stage. Known provider reasons are shown
safely, and recovery guidance reports available output usage against the recorded
limit. **Retry failed stage** preserves completed work and makes a new accounted
request for the missing stage. Partial responses cannot become notebooks or
decisions. Saved interaction and investment notebook pauses retain the current
round's completed economic work during replay and recovery. To continue an
interrupted recording, enable paid inference, select **Resume interrupted run**,
then **Retry failed stage**. Malformed JSON failures retain fixed reason codes
and bounded parser-position/count diagnostics, without raw responses or decoder
messages. The existing repair receives specific JSON-format instructions and
safe position context; malformed or partial output remains rejected.
Each stage invocation permits one output repair and one
automatic retry for an eligible transient connection, timeout, rate-limit,
conflict or server failure: at most three dispatches in total. Each dispatch is
recorded and reserved separately. Quota, authentication, permission and invalid
request errors stop for local correction. A valid server retry delay above ten
seconds stops for explicit recovery instead of retrying early. Further retry
requires an explicit action with fresh retry allowances. New country and report
requests use a 300-second client timeout; uncapped `gpt-6-luna` responses can
exceed the former 30/60-second values. Resumed runs record an audited timeout
transition at the next request boundary, and saved report versions keep their
recorded timeout ([ADR 0019](docs/adr/0019-lengthen-request-timeouts-with-audited-resume-transition.md)).
Reconciliation prices cache-written input tokens at the published cache-write
rate ([ADR 0010](docs/adr/0010-country-request-cache-write-accounting.md)).
Older traces remain replayable even if they cannot resume.

Country observations under the current observation policy cite their own
condition changes with country-local IDs (`condition:<round>:<resource>`); the
global event schedule and IDs remain researcher-only. Notebook revisions are
bounded to 200 words and 2,000 characters
([ADR 0017](docs/adr/0017-country-local-evidence-ids-and-notebook-size-bound.md)).

Provider integration follows the official [model documentation](https://developers.openai.com/api/docs/models/gpt-6-luna),
[Structured Outputs guide](https://developers.openai.com/api/docs/guides/structured-outputs)
and [pricing](https://developers.openai.com/api/docs/pricing).
The application retry policy follows the official
[rate-limit recovery guidance](https://developers.openai.com/api/docs/guides/rate-limits#retrying-with-exponential-backoff).
Incomplete-response handling follows the official
[Responses output-limit guidance](https://developers.openai.com/api/docs/guides/reasoning#allocating-space-for-reasoning).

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
