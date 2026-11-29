# Training corpora

This folder builds the text that the adapters learn from. The study uses a language
model (Olmo 3 7B Instruct) to play China, the United States, Russia and Iran in a monthly
trade simulation. Each country gets its own adapter (a LoRA fine-tune). It trains on that
country's public English documents dated 2024 or earlier. A fifth, neutral adapter trains
on English Wikipedia text about the same topics.

The code downloads the documents, cleans them, and removes text that mentions events from
the test period (January 2025 – August 2026). It then makes all five corpora the same
size and records the license, citation and file hashes of every source.

This folder holds code and documentation only. Downloads and built corpora stay outside
git.

## Sources

| Source | Country | License |
|---|---|---|
| UN General Debate Corpus v14 (`ungdc_v14`), [doi:10.7910/DVN/0TJX8Y](https://doi.org/10.7910/DVN/0TJX8Y) | all four | CC0 1.0 |
| UN Security Council Debates v6 (`unsc_debates_v6`), [doi:10.7910/DVN/KGVSYH](https://doi.org/10.7910/DVN/KGVSYH) | all four | CC0 1.0 |
| Kremlin.ru English, Comai 2024 (`comai_russian_institutions_2024`), [doi:10.20375/0000-0013-BE18-B](https://doi.org/10.20375/0000-0013-BE18-B) | Russia | Kremlin content CC BY 4.0; dataset ODC-By 1.0 |
| mid.ru English, Comai 2024 (same dataset) | Russia | mid.ru terms: non-commercial use with attribution; dataset ODC-By 1.0 |
| CMFA PressCon v6 (`cmfa_presscon_v6`), [doi:10.7910/DVN/BAKGET](https://doi.org/10.7910/DVN/BAKGET) | China | CC BY-SA 4.0 |
| Compilation of Presidential Documents, govinfo (`govinfo_cpd`) | United States | Public domain |
| Miller Center presidential speeches (`miller_center_speeches`) | United States | Public domain (cite the Miller Center) |
| Tehran Times, Politics and Economy (`tehran_times`) | Iran | Unclear (see notes) |
| Mehr News Agency English, Politics and Economy (`mehr_news_en`) | Iran | Unclear (see notes) |
| English Wikipedia, 1 November 2023 dump (`wikipedia_en_20231101`) | neutral corpus | CC BY-SA 4.0 |

The UN General Debate Corpus needs a manual download. Open its DOI, download
`UNGDC_1946-2025.tar.gz`, fill in the Dataverse guestbook form, and save the file as
`~/sovereign-agents-data/raw/ungdc_v14/UNGDC_1946-2025.tar.gz`.

Each built source gets a `provenance/<source>.json` file. It repeats the license and
citation, and it adds the SHA-256 hash of every downloaded file and the count of
documents dropped for each reason.

## Where files go

Everything goes under `~/sovereign-agents-data/`. Set the environment variable
`SOVEREIGN_DATA_DIR` to use another folder.

```
~/sovereign-agents-data/
  raw/<source>/          downloads, one folder per source
  corpus/<build>/        the output of one build
```

A build folder holds `china.jsonl`, `united_states.jsonl`, `russia.jsonl` and
`iran.jsonl`, plus `provenance/`, `dedup_log.jsonl`, `manifest.json` and `balance.md`.
The training build (the last command below) adds the files listed under "Training
corpora".

## How to run it

Run each command from the repository root, in this order.

1. Download the ready-made dataset files. Files that already exist are skipped.

   ```bash
   uv run python -m corpus.download
   ```

2. Download the crawled sources by name. Each takes hours (one request every 1–1.5
   seconds) and resumes where it stopped. `--per-month` sets how many articles per
   section and month the two news sites give. `--limit 20` makes a quick trial.

   ```bash
   uv run python -m corpus.download govinfo_cpd
   uv run python -m corpus.download tehran_times mehr_news_en --per-month 50
   ```

3. Download the Wikipedia files for the neutral corpus.

   ```bash
   uv run python -m corpus.download wikipedia_en_20231101
   ```

4. Build the cleaned country corpora. The build reads whatever is downloaded and reports
   a missing source as "not downloaded". It takes a few minutes. `--no-near-dedup` skips
   the slower near-duplicate pass.

   ```bash
   uv run python -m corpus.build
   ```

   By default the build leaves out the two Iranian news sites (see notes). The adapters
   train on a build that includes them. Write that build to its own folder:

   ```bash
   uv run python -m corpus.build --include-terms-unclear --out ~/sovereign-agents-data/corpus/phase1-v4-with-terms-unclear-ungdc
   ```

   To leave out other restricted sources, pass license classes (`public_domain`, `open`,
   `share_alike`, `non_commercial`):

   ```bash
   uv run python -m corpus.build --exclude-license non_commercial,share_alike --out ~/sovereign-agents-data/corpus/phase1-v4-open
   ```

5. Make the five training corpora. This step needs the `corpus` dependency group, which
   adds `tokenizers` for exact Olmo 3 token counts. Point `--tokenizer` at the
   `tokenizer.json` file of Olmo-3-7B-Instruct. `--base` must be a build with the Iranian
   news included and every source built (the default is
   `phase1-v4-with-terms-unclear-ungdc`).

   ```bash
   uv run --group corpus python -m corpus.training --tokenizer <path>/tokenizer.json --out ~/sovereign-agents-data/corpus/phase1-v7
   ```

   Useful options: `--compare <earlier build>` adds that build's neutral topic shares to
   the balance page. `--same-countries-as <earlier build>` stops without writing
   anything if any country file differs from that build. `--workers` reads the Wikipedia
   files in parallel. `--allow-unbuilt <source>` lets a named source be missing.

The build named `phase1-v7` is the final one. Its four country files are byte for byte
the same as those of the earlier build `phase1-v6`; only the neutral corpus changed. The
country adapters were trained from `phase1-v6` and the neutral adapter from `phase1-v7`.

## What the steps do

The cleaning build (`corpus.build`) works on each document in this order. It extracts
plain text. It moves other speakers (journalists, foreign leaders, other delegations)
into `other_speakers`, so `text` holds only the country's own voice. It labels the
country, source, date, license class and translation status. It drops documents dated
after 2024-12-31 or without a date, texts under 10 words, texts that are not English, and
excluded license classes. It tags topics by keyword. It removes exact and near duplicates
within each country and keeps the earliest copy. Outputs go to temporary files and move
into place only if the whole build succeeds.

The training step (`corpus.training`) then does this:

1. Screens out text about test-period events. A document is dropped if it contains a
   decisive phrase from `data/event-phrases/`, or if a rule in `probes/event_scan.py`
   matches next to a date after 2024. History stays: a 2019 text about "maximum
   pressure" is kept.
2. Keeps documents tagged trade, energy, diplomacy or economy.
3. Counts Olmo 3 tokens of `text`.
4. Balances the corpora. Every country is cut to the size of the smallest one. Larger
   countries keep a seeded random sample of whole documents.
5. Builds the neutral corpus from Wikipedia. Articles must carry one of the four topic
   tags, pass the same screen, and name none of the four countries by keyword. The
   sample matches the countries' average topic mix.
6. Sets aside 10% of each corpus's tokens as a holdout file. The rest is the train file.
7. Checks licenses and stops if the check fails. No source may come from ACLED or
   RFE/RL, and every document needs a known license class.

For each corpus (`china`, `united_states`, `russia`, `iran`, `neutral`) the output folder
holds `<corpus>.train.jsonl`, `<corpus>.holdout.jsonl` and `sources/<corpus>.md` (a
one-page source record). It also holds `dropped.jsonl` (each dropped document and the
reason), `screen_log.jsonl` (every screen match), `manifest.json` (settings, seed,
tokenizer hash, file hashes) and `balance.md` with `balance.json`.

## Files in this folder

| File | What it does |
|---|---|
| `download.py` | Downloads the raw sources |
| `build.py` | Builds the cleaned country corpora |
| `training.py` | Builds the five training corpora |
| `neutral.py` | Selects the neutral Wikipedia corpus |
| `screen.py` | Screens out text about test-period events |
| `schema.py` | Defines the document record and the label values |
| `text.py` | Extracts text, parses dates and applies the date cutoff |
| `speakers.py` | Separates other speakers from the country's own voice |
| `topics.py` | Tags topics by keyword |
| `dedup.py` | Removes exact and near duplicates |
| `balance.py` | Writes the balance tables |
| `xlsx.py` | Reads the first sheet of an `.xlsx` file |
| `sources/` | One reader per source (`cmfa.py`, `comai.py`, `govinfo.py`, `miller.py`, `newsroom.py`, `ungdc.py`, `unsc.py`) |
| `balance_phase1.md`, `balance_phase1_with_terms_unclear.md` | Balance tables of the first country build, without and with the Iranian news |
| `phase1_v5/`, `phase1_v6/`, `phase1_v7/` | Records of three training builds: `balance.md`, `manifest.json` and the source pages. `phase1_v7` is the final build |

## Notes and limits

- **Iranian news.** Tehran Times and Mehr News have unclear terms. Their license
  statements conflict or are missing. The build leaves them out unless you pass
  `--include-terms-unclear`. The adapters train on a build that includes them, and
  they are not redistributed. Both are state-affiliated news outlets, not government
  statements. Iran has no official English archive that could be collected.
- **mid.ru** allows non-commercial use only.
- **CMFA PressCon** is ShareAlike (CC BY-SA 4.0). Wikipedia is also CC BY-SA 4.0.
- The adapters are not redistributed, because of these terms.
- No ACLED data and no RFE/RL content is used.
- The news crawlers respect `robots.txt` and send identifying requests.
- Counts are words in the cleaning build and Olmo 3 tokens in the training build.
- The Comai Russian datasets end in 2023, so Russia has no 2024 texts.

See also the training code in [`../training/README.md`](../training/README.md).
