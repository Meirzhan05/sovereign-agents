# Sovereign Agents

Senior research project, Stetson University, Fall 2026.
Author: Meirzhan Saparov. Advisor: Subhankar Banerjee.

**Research question.** Does training a language model on a country's own documents
change what the model says and what it does when it plays that country?

The project builds a monthly trade simulation of China, the United States, Russia and
Iran, driven by real 2024–2026 trade data. Each country is played by a language model.
We compare three versions of one open 7-billion-parameter model (Olmo 3 7B Instruct):

- the **base model**, with no further training;
- a **neutral adapter**, trained on English Wikipedia text about the same topics;
- four **country adapters**, each trained on that country's own public documents.

We measure what the models **say** with 24 policy questions scored by a blind model
judge, and what they **do** in 30 simulation runs of 26 months each.

Main results, in short:

- Country documents changed what the models say. The China adapter was recognized as
  China in 76% of blind judgments (chance is 20%). The China, Russia and Iran adapters
  moved toward their countries' stated positions.
- In the simulation, neither trained version made a single trade offer to another
  country. The base model made 72 offers. The neutral adapter behaved like the country
  adapters, which points to the training method, not to the countries' documents.
- The standard checks of a trained model all passed and did not show this loss of
  offers.

The full study is described in the final paper, which is submitted separately.

## Contents

- [Major features](#major-features)
- [Repository organization](#repository-organization)
- [Requirements and dependencies](#requirements-and-dependencies)
- [Setup and installation](#setup-and-installation)
- [Configuration](#configuration)
- [Running the work](#running-the-work)
- [Data and files that are not in this repository](#data-and-files-that-are-not-in-this-repository)
- [Third-party materials and licenses](#third-party-materials-and-licenses)
- [Known limitations](#known-limitations)
- [Use of AI tools](#use-of-ai-tools)
- [License](#license)

## Major features

- **Trade simulation (`sovereign_agents/`).** Four countries trade crude oil, liquefied
  natural gas, pipeline gas, soybeans and wheat. One round is one real month. Each
  month, every country forecasts how partners would respond, makes or declines offers,
  answers offers from others, buys or sells on a passive world market, and updates a
  short private notebook. Needs, supply and world prices come from published
  statistics. The engine checks every model reply against a fixed JSON format and asks
  once for a repair when a reply is invalid.
- **Dashboard and command-line tool.** A Streamlit dashboard starts, watches, replays
  and reports on runs. The same runs can be started and replayed from the command line.
  Every run is saved as a recording that can be replayed without any model.
- **Country document corpora (`corpus/`).** Download and build scripts for English
  documents from each government (foreign ministry press conferences, presidential
  documents, Kremlin texts, United Nations speeches and debates, Iranian English-language
  news) and a neutral Wikipedia corpus matched on topic. Every source records its
  license, citation and file hashes.
- **Adapter training (`training/`).** LoRA training of the five adapters on
  Olmo 3 7B Instruct, with held-out loss and forgetting evaluations.
- **Real-world trade data (`tradeflows/`).** Monthly trade tables for the five
  commodities from customs and energy statistics, world prices, a table of dated
  real-world events, and the builder for the simulation's input file.
- **Checks reported in the paper.** The loss on held-out documents and the forgetting
  test on unrelated Wikipedia text (`training/evaluate.py`, `training/forgetting.py`),
  the check that adapters reply in the simulation's JSON format
  (`probes/adapter_json_check.py`), and the policy-question check, which is the "says"
  half of the study (`probes/differentiation.py`). `probes/event_scan.py` finds texts
  that mention the test-period events, so that the corpus build can leave them out.
- **Scoring (`holdout_scoring/`, `baseline_forecasts/`).** Export of simulation
  recordings to tables and the measures reported in the paper.

## Repository organization

| Path | What it holds |
| --- | --- |
| `app.py` | Entry point of the Streamlit dashboard |
| `sovereign_agents/` | Simulation engine, model providers, recordings, dashboard views and reports |
| `corpus/` | Download and build code for the country and neutral training corpora |
| `training/` | Adapter training, evaluation, configurations and the server's pinned package versions |
| `tradeflows/` | Real trade data download and build, world prices, events, simulation input file |
| `probes/` | The JSON format check, the policy-question check and the event-text search |
| `holdout_scoring/` | Export of runs to tables and the test measures |
| `baseline_forecasts/` | The simple forecast used as a comparison |
| `data/` | Fixed study files the code reads: the policy questions, the event phrase lists, the comparison forecast and the known-events list |
| `serving/` | Scripts and a guide to serve Olmo 3 and the adapters with vLLM on a GPU server |
| `pyproject.toml`, `uv.lock` | Python project and exact locked dependency versions |
| `.env.example` | Template for local settings (copy to `.env`) |

**References to development records.** Comments and source labels in the code, in the
fixed data files and in the corpus records name files under `docs/` (decision records,
called ADRs, the test plan and source notes), `AGENTS.md` (the project rules) and
`STATUS.md` (the progress log). These were the working documents of the project. They
are not among the current files of this repository. The labels are kept as written,
because many of them are written into the built data files or are in files whose hashes
are recorded. The final paper describes the decisions that these records hold.

## Requirements and dependencies

**To run the dashboard and replay (any computer):**

- macOS or Linux (run locking uses POSIX file locks).
- Python 3.12 to 3.14 (developed on 3.13).
- [uv](https://docs.astral.sh/uv/) to install the locked dependencies.
- Python packages, installed by `uv sync` from `uv.lock`: Streamlit, OpenAI Python
  client, python-dotenv, NumPy; for code checks, mypy and Ruff. The corpus
  tokenizer step also uses Hugging Face `tokenizers` (`uv sync --group corpus`).

**To train adapters and run new simulations (GPU server):**

- One or two NVIDIA GPUs with 24 GB of memory (the study used two RTX 4090 cards).
- vLLM 0.32.0 to serve the model and adapters (see [`serving/README.md`](serving/README.md)).
- The training environment in `training/requirements-train.txt` (PyTorch,
  Transformers, PEFT, TRL, Accelerate, Datasets, bitsandbytes and their dependencies).
- Disk space for the model (about 15 GB), the Wikipedia dump (11.6 GB), the other
  downloads and the built corpora.

**Optional paid services:**

- An Anthropic API key, only for the judging step of the policy-question check.
- An OpenAI API key, only for the earlier synthetic-world runs and their written report.

## Setup and installation

```bash
git clone https://github.com/Meirzhan05/sovereign-agents.git
cd sovereign-agents
uv sync --python 3.13
```

Check the installation. This needs no network, no GPU and no keys:

```bash
uv run python -m sovereign_agents --help
```

Optional code checks:

```bash
uv run mypy sovereign_agents app.py
uv run ruff check sovereign_agents app.py
```

## Configuration

Copy the template and fill in only what you need:

```bash
cp .env.example .env
```

| Setting | Needed for |
| --- | --- |
| `LOCAL_MODEL_API_KEY` | Runs on the self-hosted model (the key set on the vLLM server) |
| `LOCAL_MODEL_BASE_URL` | Address of the vLLM server (default `http://127.0.0.1:18473/v1`, reached through an SSH tunnel) |
| `LOCAL_MODEL_ID`, `LOCAL_MODEL_REVISION` | The served base model and its exact revision |
| `LOCAL_MODEL_COUNTRY_MODELS` | Which adapter plays each country, for example `CN=m7-run1-china,US=m7-run1-united_states,RU=m7-run1-russia,IR=m7-run1-iran`; empty means the base model |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | Only the earlier synthetic-world runs |
| `SOVEREIGN_RUNS_DIR` | Where recordings are saved (default `runs/`, ignored by Git) |
| `SOVEREIGN_DATA_DIR` | Where downloads, corpora and built tables are saved (default `~/sovereign-agents-data/`) |

`.env` is ignored by Git. Never commit keys.

## Running the work

### Dashboard and replay

```bash
uv run streamlit run app.py
```

Open http://127.0.0.1:8501. The dashboard opens with no run and sends no model request
until you start one. To replay a saved recording from the command line (no model, no
key):

```bash
uv run python -m sovereign_agents --replay runs/traces/<run_id>.json
uv run python -m sovereign_agents.report_v11 runs/traces/<run_id>.json --markdown report.md
```

### Reproducing the study

The full study needs the GPU server. The steps below follow the order of the paper.
Each package README gives the details and all options.

1. **Serve the base model** with vLLM and open an SSH tunnel to it. See
   [`serving/README.md`](serving/README.md).
2. **Build the corpora** ([`corpus/README.md`](corpus/README.md)). One source (the UN
   General Debate Corpus) needs a short form on Harvard Dataverse before download.

   ```bash
   uv run python -m corpus.download
   uv run python -m corpus.build
   ```

3. **Train the five adapters** ([`training/README.md`](training/README.md)), with the
   configurations in `training/configs/m7-run1-*.toml`, then serve them with
   [`serving/start-olmo-adapters.sh`](serving/start-olmo-adapters.sh). The training run in
   the study is named `m7-run1`, so its adapters are served as `m7-run1-china` and so on.
4. **Build the simulation's input file** from published data
   ([`tradeflows/README.md`](tradeflows/README.md)), and check it:

   ```bash
   uv run python -m tradeflows.world_inputs --window holdout --download-legal
   uv run python -m sovereign_agents.world_loader FILE
   ```

5. **Run the 30 simulations** (three versions of the model, two modes, five seeds). The
   runner skips finished runs, so it can be stopped and restarted:

   ```bash
   uv run python -m sovereign_agents.holdout_runs --world-inputs FILE --out DIR
   ```

6. **Export and score the runs** ([`holdout_scoring/README.md`](holdout_scoring/README.md)):

   ```bash
   uv run python -m holdout_scoring.export_v11 TRACE --condition country --run 1 --out DIR
   ```

7. **Run the policy-question check.** The questions, expected positions and measures
   are fixed in [`data/policy-questions.md`](data/policy-questions.md).
   Only the judging step is paid; it reads the Anthropic key from a file.

   ```bash
   uv run python -m probes.differentiation generate --out DIR
   uv run python -m probes.differentiation prepare --out DIR
   uv run --with anthropic python -m probes.differentiation judge --out DIR --allow-paid
   uv run python -m probes.differentiation analyze --out DIR
   ```

## Data and files that are not in this repository

Some files are too large for GitHub, are owned by others, or have licenses that do not
allow redistribution. The repository holds the code that downloads and rebuilds them,
and records of each source (URL, retrieval date, license and SHA-256 hash).

| Item | Why it is not here | How to get it |
| --- | --- | --- |
| Olmo 3 7B Instruct weights | Large; published by Ai2 | Hugging Face, `allenai/Olmo-3-7B-Instruct`, revision `6e5971d9eba42665f5bd5a0fcf047f299ce1dccc` |
| Raw source documents and built corpora | Large; several sources have their own terms | Rebuild with `corpus.download` and `corpus.build` |
| Trained adapters | Trained on text whose licenses limit redistribution (ShareAlike, non-commercial and unclear terms) | Retrain with `training/`; authorized reviewers can ask the author for a copy |
| Trade and price downloads, built tables and the simulation input file | Large; rebuilt from public sources | Rebuild with the `tradeflows` commands |
| Recordings of the 30 simulation runs and the policy-question outputs | Large; kept on the research server | Authorized reviewers can ask the author or the advisor |
| API keys and server address | Secrets | Not shared; use your own |

## Third-party materials and licenses

### Software

| Package | Use | License |
| --- | --- | --- |
| [Streamlit](https://streamlit.io) | Dashboard | Apache 2.0 |
| [OpenAI Python](https://github.com/openai/openai-python) | Client for the OpenAI API and for the vLLM server's compatible API | Apache 2.0 |
| [python-dotenv](https://github.com/theskumar/python-dotenv) | Reads `.env` | BSD 3-Clause |
| [NumPy](https://numpy.org) | Numerical work | BSD 3-Clause |
| [Hugging Face Tokenizers](https://github.com/huggingface/tokenizers) | Token counts for the corpora | Apache 2.0 |
| [vLLM](https://github.com/vllm-project/vllm) | Serves the model and adapters | Apache 2.0 |
| [PyTorch](https://pytorch.org) | Training | BSD 3-Clause |
| [Transformers](https://github.com/huggingface/transformers), [PEFT](https://github.com/huggingface/peft), [TRL](https://github.com/huggingface/trl), [Accelerate](https://github.com/huggingface/accelerate), [Datasets](https://github.com/huggingface/datasets) | Training and LoRA adapters | Apache 2.0 |
| [bitsandbytes](https://github.com/bitsandbytes-foundation/bitsandbytes) | Optional quantized training | MIT |
| [Anthropic Python SDK](https://github.com/anthropics/anthropic-sdk-python) | Judging step of the policy-question check | MIT |
| [mypy](https://mypy-lang.org), [Ruff](https://docs.astral.sh/ruff/) | Code checks | MIT |

Exact versions are in `uv.lock` and `training/requirements-train.txt`.

### Models

| Model | Use | License or terms |
| --- | --- | --- |
| Olmo 3 7B Instruct (Ai2), `allenai/Olmo-3-7B-Instruct` | The model under study; all adapters are trained from it | Apache 2.0 |
| Claude Opus 5.5 (Anthropic), through the Anthropic API | Judge in the policy-question check | Anthropic commercial terms |
| OpenAI `gpt-6-luna`, through the OpenAI API | Agents in the earlier synthetic-world runs only | OpenAI terms of use |

### Training documents

| Source | Country | License or terms |
| --- | --- | --- |
| CMFA PressCon v6, Chinese Foreign Ministry press conferences (Mochtak and Turcsanyi), [doi:10.7910/DVN/BAKGET](https://doi.org/10.7910/DVN/BAKGET) | China | CC BY-SA 4.0 |
| Compilation of Presidential Documents, [govinfo.gov](https://www.govinfo.gov) | United States | Public domain |
| Miller Center presidential speeches, University of Virginia | United States | Public domain; cite the Miller Center |
| Kremlin.ru and mid.ru English texts, Comai 2024 collection, [doi:10.20375/0000-0013-BE18-B](https://doi.org/10.20375/0000-0013-BE18-B) | Russia | Kremlin content CC BY 4.0; mid.ru non-commercial use with attribution; collection ODC-By 1.0 |
| Tehran Times and Mehr News Agency, English editions | Iran | Terms unclear; used for research training only and not redistributed |
| UN General Debate Corpus v14, [doi:10.7910/DVN/0TJX8Y](https://doi.org/10.7910/DVN/0TJX8Y) | All four | CC0 1.0 |
| UN Security Council Debates v6, [doi:10.7910/DVN/KGVSYH](https://doi.org/10.7910/DVN/KGVSYH) | All four | CC0 1.0 |
| English Wikipedia, dump of November 1, 2023 (Hugging Face `wikimedia/wikipedia`) | Neutral corpus | CC BY-SA 4.0 |

### Simulation data

| Source | Use | License or terms |
| --- | --- | --- |
| China customs statistics (General Administration of Customs) | China's monthly imports | Public statistics; cited |
| [UN Comtrade](https://comtradeplus.un.org) | Monthly trade between the countries | UN Comtrade terms of use |
| [U.S. Energy Information Administration](https://www.eia.gov) | Energy trade and production | Public domain |
| [World Agricultural Supply and Demand Estimates and PSD](https://www.usda.gov/oce/commodity/wasde), USDA | Soybean and wheat supply and use | Public domain |
| [World Bank Commodity Price Data (Pink Sheet)](https://www.worldbank.org/en/research/commodity-markets) | Monthly world prices | CC BY 4.0 |
| OPEC Annual Statistical Bulletin, editions 2019–2024 | Russia's and Iran's energy totals | OPEC terms; cited |
| United Against Nuclear Iran tanker tracker | A secondary estimate of Iran's crude exports, in scoring | UANI terms of use; cited |
| [JODI-Oil](https://www.jodidata.org/oil/) | Monthly crude oil totals, 2010–2015 | JODI terms; cited |
| UN Energy Statistics Yearbook and Canada Energy Regulator conversion tables | Unit conversion factors | Publishers' terms; cited |
| News pages on Russia's 2025 energy exports | Rough yearly totals where no official figure exists | Cited in `tradeflows/energy_fill.py` |

Each download step records the source, the retrieval date and a SHA-256 hash for every
file it downloads. The package READMEs describe the sources, and the final paper
gives the full references.

## Known limitations

- **One base model, one recipe, one seed.** Results come from Olmo 3 7B Instruct and
  one training recipe with one random seed, and five simulation runs per condition.
- **Little trading activity.** The base model held in 98.5% of its decisions, so there
  was little room for differences between the model versions to show.
- **One neutral control.** It differs from the country corpora in the kind of text
  (encyclopedia text against speeches, press conferences and news), not only in
  viewpoint.
- **The judge was not checked against a person.** One language model made all judgments
  of the policy answers.
- **Rules added during the runs.** Three rules for replies that stayed invalid after
  one repair were added at or during the test runs, and 11 of the 30 runs were resumed
  under one of them.
- **Data gaps.** Some values for Iran are labeled estimates, because Iran's trade is not
  fully reported. Two planned scoring measures could not be computed from the published
  customs data.
- **The research question was set after the results were seen**, so the results are
  exploratory, not tests of hypotheses fixed in advance.
- **English documents only**, and the expected country positions are the author's
  reading of each government's public record.
- **Reproduction needs a GPU server.** New simulation runs and training need the GPUs
  and downloads described above. The dashboard and replay run on any computer.
- **No automated test suite.** The repository keeps only the checks whose results the
  paper reports, not the unit tests used during development.
- **Earlier stages remain in the code.** The engine still supports the earlier
  synthetic worlds that came before the real-data simulation, so that their recordings
  still replay.

The final paper discusses these limitations in full.

## Use of AI tools

AI tools were used in this project. The final paper's section "Generative AI and
External Tool Disclosure" states how.

## License

The code and documentation written for this project are released under the
[MIT License](LICENSE). Third-party data, documents and models keep their own licenses,
listed above.
