# Country-document corpus (phase 1)

English training text for the four country LoRA adapters on Olmo 3 7B Instruct
(ADRs 0030 and 0031). This folder holds code and documentation only. Raw downloads
and the built corpus stay outside git, under `~/sovereign-agents-data/` (override with
`SOVEREIGN_DATA_DIR`):

```
~/sovereign-agents-data/
  raw/<source>/                 downloads, one folder per source (archives unpacked into extracted/)
  corpus/phase1-v4/             (phase1-v1 to -v3 are earlier builds, kept for comparison;
                                phase1-v4-with-terms-unclear is the opt-in variant below)
    china.jsonl  united_states.jsonl  russia.jsonl  iran.jsonl
    provenance/<source>.json    license, citation, file hashes and drop counts per source
    dedup_log.jsonl             every dropped duplicate and the copy that was kept
    manifest.json               cutoff, settings, code commit
    balance.md / balance.json   the balance tables
```

## Rerun

```bash
uv run python -m corpus.download
```

```bash
uv run python -m corpus.build
```

`corpus.download` with no arguments fetches the ready-made dataset files and skips files
that already exist. The crawled sources are fetched by name; each takes hours at one
request every 1-1.5 seconds and resumes where it stopped:

```bash
uv run python -m corpus.download govinfo_cpd
```

```bash
uv run python -m corpus.download tehran_times mehr_news_en --per-month 50
```
 `corpus.build` reads whatever is present, so it can be rerun after each
new download; a missing source is reported as "not downloaded". `--no-near-dedup` skips
the slower near-duplicate pass. The full build takes a few minutes on a laptop.

Tests:

```bash
uv run pytest corpus/tests -q
```

The corpus tests also run with the rest of the suite (`uv run pytest`).

Text without a clear license (`terms_unclear`, the two Iranian news sites) is left out
by default. Including it is an explicit choice, and the manifest records it
(`terms_unclear_included`); keep such a build apart from the default one:

```bash
uv run python -m corpus.build --include-terms-unclear --out ~/sovereign-agents-data/corpus/phase1-v4-with-terms-unclear
```

To leave out further restricted sources, pass license classes (`public_domain`, `open`,
`share_alike`, `non_commercial`):

```bash
uv run python -m corpus.build --exclude-license non_commercial,share_alike --out ~/sovereign-agents-data/corpus/phase1-v4-open
```

## What the build does

1. **Extract** plain text (HTML stripped, Unicode and whitespace normalized; UN speaker
   labels such as `Mr. Li (China) (interpretation from Chinese):` removed).
2. **Separate other speakers.** `text` holds only the country's own voice. Turns by
   other speakers move to `other_speakers`, a list of `{role, speaker, text}` kept in
   the record so a later decision can include or exclude them:
   `journalist_question` (CMFA questions, `Question:` turns on kremlin.ru and mid.ru,
   `Q.` turns in govinfo), `foreign_speaker` (kremlin.ru and mid.ru turns marked
   `(retranslated)`, foreign leaders such as `President Xi.` in govinfo transcripts)
   and `other_delegation` (another delegation's speech left inside a UN Security
   Council speech file by the upstream split). Word counts, the English check,
   topics and deduplication use `text` only.
3. **Label** each document: `country`, `source`, `source_doc_id`, `url`, `date`
   (with `date_precision`), `document_type`, `language` (always `en`),
   `translation_status` (`original_english`, `official_translation`,
   `unofficial_translation` — the government's own English marked "unofficial
   translation" — `machine_translation`, or `unknown_origin` — a publisher that mixes
   original English with its own renderings of non-English reports without saying
   which — with a `translation_note`), `license`,
   `license_class` (`public_domain`, `open`, `share_alike`, `non_commercial` or
   `terms_unclear`, for sites whose license statements conflict or are missing),
   `title`, `speaker`. A raw item that cannot be labeled (no id, bad metadata) is
   counted as `dropped_invalid_record_*` instead of stopping the build.
4. **Drop** documents dated after **2024-12-31** or with no readable date, any
   excluded license classes (none by default), texts under 10 words, and texts that
   are not English: mostly Latin script, with English function words outnumbering
   French, Spanish, German, Italian and Portuguese ones.
5. **Tag topics** by keyword (trade, energy, agriculture_food, economy, finance,
   sanctions, diplomacy, security_military, nuclear_nonproliferation, technology,
   climate_environment, human_rights). Tags are descriptive only; nothing is filtered by
   topic until that decision is made.
6. **Deduplicate** within each country: exact duplicates (same normalized words) and
   near duplicates (MinHash over word 5-grams, estimated Jaccard ≥ 0.8). The earliest
   copy is kept.
7. **Write** one JSONL file per country, a provenance record per source, and the
   balance tables (words per country, per source, per translation status, per
   license class, per year, topic shares and set-aside words). Outputs are written to
   temporary files and moved into place only when the whole build succeeds. The
   manifest records the code commit and whether the corpus code had uncommitted
   changes; bump `CORPUS_VERSION` in `build.py` whenever labeling or filtering changes.

Counts are words, not Olmo tokens; English prose is roughly 1.3 tokens per word. Exact
token counts need the Olmo tokenizer and can be added on the Stetson server.

## Phase 1 balance (phase1-v4, November 3, 2026)

Full tables: [`balance_phase1.md`](balance_phase1.md) for the default build and
[`balance_phase1_with_terms_unclear.md`](balance_phase1_with_terms_unclear.md) for the
opt-in build (copies of the built `balance.md`; counts only, no document text). Both are
built from the eight downloaded sources (everything except the UN General Debate
Corpus) by code commit 36c7c27 (277e5a1 before the history rewrite) plus the review fixes, committed as the next commit.

| Country | Default: documents | Default: words | With `terms_unclear`: documents | With `terms_unclear`: words | Set aside (other speakers) |
|---|---:|---:|---:|---:|---:|
| China | 36,702 | 6,181,040 | 36,702 | 6,181,040 | 1,334,849 |
| United States | 21,485 | 28,355,622 | 21,485 | 28,355,622 | 1,351,726 |
| Russia | 63,723 | 35,300,177 | 63,723 | 35,300,177 | 1,604,240 |
| Iran | 457 | 384,450 | 22,787 | 6,876,747 | 0 |

The default build leaves out `terms_unclear` text, which is all of the Iranian news, so
Iran keeps only its Security Council speeches and the largest/smallest ratio is 91.8x.
With `--include-terms-unclear` Iran has 6.88 million words (Tehran Times 10,442 articles,
3.51 million words; Mehr News 11,888 articles, 2.98 million; UN speeches 0.38 million),
China is the smallest country and the ratio is 5.7x. The owner decided on November 3,
2026 to train on the news text: adapters use the opt-in build, which is on the Stetson
server (`docs/adr/0035-train-iran-on-terms-unclear-news.md`).

What changed since phase1-v2 (October 27): govinfo (keyless, 15,679 documents, 21.9
million words) brings US 2009-2024 presidential documents; its reporters' questions
(0.65 million words) and foreign leaders' remarks (0.70 million) are set aside, and
Miller Center keeps 62 fewer speeches, now near-duplicates of their govinfo copies.
Tehran Times and Mehr News are sampled at up to 50 articles per month per section
(Politics, Economy). Near-duplicate removal dropped 70 Tehran Times and 16 Mehr
articles. phase1-v4 differs from phase1-v3 in the default license filter, Mehr's
`unknown_origin` label, and 44 article pages now downloaded: 40 were lost to a bug in
the collector, which sent non-ASCII paths (such as "Erdoğan") unencoded, and 4 to
transient errors.

Iran's gap is in kind as much as size, even with the news included:

- 94% of Iran's words (6.49 million) are state-affiliated news reports, not government
  statements. They quote officials but are written by journalists, and nothing in them
  is set aside as other speakers. Iran's own official voice is still only its 0.38
  million words of Security Council speeches.
- Of Iran's 6.88 million words, 3.90 million are `original_english` (Tehran Times and
  the UN speeches) and 2.98 million are Mehr's `unknown_origin` text.
- With the news, Russia has 5.1 times Iran's words and the US 4.1 times; capping every
  country at the smallest (China) would leave about 24.7 million words in total.
- Iran's news text is 2015-2024 (0.33-0.84 million words a year); before 2015 it has
  only UN speeches (under 20,000 words a year).
- Excluding `non_commercial` (mid.ru) would remove 16.0 million of Russia's words.
- Still missing for Iran: its UN General Debate speeches (with the UNGDC owner step
  below) and any official Iranian government English archive (IRNA, the foreign
  ministry and the president's site could not be collected; see "Iran: English
  sources"). Russia's sources stop at 2023, and 3.2 million of the US words are Miller
  Center speeches from before 1990.

## Sources

| Source (folder) | Country | Status | License | Translation status |
|---|---|---|---|---|
| UN General Debate Corpus v14 (`ungdc_v14`), [doi:10.7910/DVN/0TJX8Y](https://doi.org/10.7910/DVN/0TJX8Y) | all four | **Owner step** (guestbook form) | CC0 1.0 | US original; others official translation (UN English text) |
| UN Security Council Debates v6 (`unsc_debates_v6`), [doi:10.7910/DVN/KGVSYH](https://doi.org/10.7910/DVN/KGVSYH) | all four (Iran as non-member) | Downloaded | CC0 1.0 | Per speech, from the UN record's "interpretation from …" / "spoke in …" markers anywhere in the speaker's own words |
| Kremlin.ru English, Comai 2024 (`comai_russian_institutions_2024/kremlin.ru_en_2024`), [doi:10.20375/0000-0013-BE18-B](https://doi.org/10.20375/0000-0013-BE18-B) | Russia | Downloaded (to 2023-12-31) | Kremlin content CC BY 4.0; dataset ODC-By 1.0 | Official translation; foreign speakers set aside |
| mid.ru English, Comai 2024 (`…/mid.ru_en_2024`) | Russia | Downloaded (to 2023-12-31) | mid.ru terms: non-commercial use with attribution; dataset ODC-By 1.0 | Official translation, or unofficial translation where mid.ru marks it so; foreign speakers set aside |
| CMFA PressCon v6 (`cmfa_presscon_v6`), [doi:10.7910/DVN/BAKGET](https://doi.org/10.7910/DVN/BAKGET) | China | Downloaded | CC BY-SA 4.0 | Official translation (Foreign Ministry English transcripts); `text` is the answer, the question is set aside |
| Compilation of Presidential Documents, govinfo (`govinfo_cpd`) | US | Downloaded (no key: public sitemaps and MODS metadata) | Public domain | Original English; foreign leaders and reporters set aside |
| Miller Center presidential speeches (`miller_center_speeches`) | US | Downloaded | Public domain; cite the Miller Center | Original English |
| Tehran Times, Politics and Economy (`tehran_times`) | Iran | Collected (monthly sample, 2016-2024); left out by default (`terms_unclear`) | `terms_unclear`: no license for its own articles; footer gives Mehr's CC BY 4.0 line | Original English (outlet's own English) |
| Mehr News Agency English, Politics and Economy (`mehr_news_en`) | Iran | Collected (monthly sample, 2015-2024); left out by default (`terms_unclear`) | `terms_unclear`: meta tag says CC BY 4.0, footer says "All rights reserved" | `unknown_origin` (mixes English reports with renderings of Persian ones) |

Each built `provenance/<source>.json` repeats the license, citation and notes and adds
SHA-256 hashes of the downloaded files and the per-reason drop counts.

License cautions: mid.ru allows non-commercial (research) use only, and CMFA PressCon is
ShareAlike. Both are fine for training here but limit how adapters or derived data can
be released. Tehran Times and Mehr are `terms_unclear`: collected for research
training, with robots.txt respected, but their license statements conflict or are
missing, so the build leaves them out unless `--include-terms-unclear` is given. The
owner chose to train on them (ADR 0035); adapters trained on them are not released. No ACLED data and no RFE/RL content is used.

### UN General Debate Corpus (in the build since November 5, 2026)

The archive was downloaded on November 5, 2026 through the Dataverse guestbook (filled
in with the owner's approval) and is on the Stetson server at
`~/sovereign-agents-data/raw/ungdc_v14/` with a `download.json` record and SHA-256
`55077dcc…f8e5`. The first real build read 312 speeches of the four countries, kept 283
(1.20 million words), dropped 25 Republic of China speeches from before 1972 and 4 from
2025. The original instructions follow, for a fresh machine.

**UN General Debate Corpus v14.** Open <https://doi.org/10.7910/DVN/0TJX8Y>, choose
Access Dataset → Download for `UNGDC_1946-2025.tar.gz` (71 MB), fill in the Dataverse
guestbook form, and save the file as
`~/sovereign-agents-data/raw/ungdc_v14/UNGDC_1946-2025.tar.gz`. Then rerun
`corpus.build`. (The reader is tested on a synthetic archive; check the first real
build's `provenance/ungdc_v14.json` counts.) Rechecked on 2026-11-01: the Dataverse API
still answers "You may not download this file without the required Guestbook response"
(guestbook 483), and the form asks for personal details, so this stays an owner step.
The archive also holds Iran's General Debate speeches (about 50, one a year), so no
separate scraper for them was written.

govinfo needs no API key since November 1: `corpus.download govinfo_cpd` lists the
Daily Compilation (2009-2024) from govinfo's public DCPD sitemaps (named in its
robots.txt), reads each package's issue date and title from its public MODS file, and
fetches the page from the public content link, at one request per second (two per
document, about nine hours). It resumes where it stopped (a document counts as
downloaded once its `.json` metadata is written; pages are written atomically).
Packages that answer 404 go to `raw/govinfo_cpd/unavailable.json`, and packages issued
after the cutoff to `after_cutoff.json`, so neither is fetched again; packages that still
fail after retries are listed in `failed.json`, rewritten at the end of every run. The
issue date and title come from the package's own MODS `originInfo` and `titleInfo`.
Only in the 2025 numbering does the run stop at the first package issued more than a
month after the cutoff; a late date in an earlier year is skipped. The yearly checklist, nomination and digest packages are skipped. `--limit 20`
makes a quick trial. The 1993-2009 Weekly Compilation needs one request per granule
and is left for a later phase. `GOVINFO_API_KEY` is no longer used.

## Iran: English sources

Iran has no ready-made English corpus. Phase1-v2 had Iran only through its Security
Council speeches. On 2026-11-01 each candidate's robots.txt and terms were checked
before anything was collected (user agent `sovereign-agents-corpus/0.1 (academic
research; ...)`):

| Source | robots.txt | Access from here | License or terms found | Decision |
|---|---|---|---|---|
| tehrantimes.com (state-affiliated daily) | Allows all but `/search`; yearly sitemaps back to 2006 | Opens; archive filterable by section and date, but the section archive is empty before 2016 | No license for its own articles; footer: "All Content by Mehr News Agency is licensed under a Creative Commons Attribution 4.0 International License" | **Collected** (`tehran_times`) |
| en.mehrnews.com (semi-official agency) | Allows all but `/search` | Opens; same archive software | Meta tag: CC BY 4.0; visible footer: "All rights reserved" | **Collected** (`mehr_news_en`) |
| en.irna.ir (state news agency) | Allows all but `/search`, `/admin` and similar; sitemaps 2023 onward | Article pages return a JavaScript bot-challenge page | None found | Not collected (would mean getting past bot detection) |
| en.mfa.ir / en.mfa.gov.ir (Foreign Ministry) | Unreadable: 307 redirect loop | Redirect loop | None found | Not collected |
| un.mfa.ir/en (Iran's UN mission) | Unreadable: 307 redirect loop (MFA platform) | Redirect loop | None found | Not collected (iran.un.org is the UN country team, not Iran's mission) |
| UN Digital Library: letters and statements by Iran's Permanent Representative | digitallibrary.un.org disallows `/search` (crawl delay 5 s); documents.un.org disallows `/doc`, `/access` and `/api` | Opens | UN terms | Not collected: listing needs the disallowed search |
| Iran's UN General Debate speeches | (in UNGDC v14) | Owner step above | CC0 | Arrives with UNGDC v14 |
| presstv.ir (now presstv.co.uk, state broadcaster) | None (404) | Opens | "© Press TV. All rights reserved" | Not collected in this pass (explicitly all rights reserved; different site software) |
| president.ir/en (President's office) | Allows all; the sitemap index lists one page | Opens, but English pages are reachable only by numeric id, and older ids (100000, 120000) return 404 | "© Official Website of the President"; no open license | Not collected (no dated listing) |
| english.khamenei.ir, leader.ir/en, en.isna.ir, shana.ir | Checked 2026-10-26 | 403, redirect loop, bot challenge, 404 | None found | Not collected |

**How the two news sites are collected.** Both run the same "Newsroom" site software,
so one reader (`corpus/sources/newsroom.py`) handles them. For each month from January
2015 to December 2024 and each of the Politics and Economy sections, the archive is
listed on days 8, 16, 24 and the month's last day, and up to `--per-month` articles
(50 since phase1-v3) are taken, spread evenly through the month's listed items. The
section filter is the topic filter: Sports, Culture, Society, Tourism and International
are never fetched, and each page's own `article:section` tag is checked again when
reading. Requests go out one at a time, 1.5 seconds apart, with an identifying user
agent that names the repository. Non-ASCII characters in article paths (such as
`Erdoğan`) are percent-encoded. Each site's raw folder keeps the robots.txt copy, a
`collection.json` log (settings, user agent, terms seen, start time), the monthly
listings and, per article, the raw page beside a `.json` with its URL, download time and
SHA-256. Pages that still fail after retries are listed in `failed.json` (rewritten at
the end of every run, so a later run retries them), pages the site answers 404/410 for
in `unavailable.json` (not asked again), and an empty monthly listing is asked again on
the next run. Dates are Tehran calendar days (UTC+3:30), so an article published late
on December 31 (UTC) counts as January 1 and is dropped. Closing desk sign-off lines
such as `MA/MA`, `MNA/SPUTNIK`, `MNA` or `END` are removed; a closing acronym of four
or more letters (`IRGC`, `OPEC.`) is kept as text.

These are news reports by state-affiliated outlets, not official statements: they
report and quote Iranian officials in the outlet's own English. Tehran Times is an
English daily and is labeled `original_english`; Mehr's English service mixes English
reports with renderings of Persian Mehr reports without marking them, so it is labeled
`unknown_origin`. Both carry a translation note. The two outlets belong to the same
organization and can carry the same item; near-duplicate removal keeps the earlier copy.

Not used: RFE/RL (forbids AI training; not Iranian government text) and the Persian
datasets (Khamenei speeches, pn_summary), which are not English. The 7th Development
Plan has no official English version.

## Training corpora (phase1-v7, November 12, 2026)

`corpus.training` turns a cleaned build into what the five adapters train on: the four
country corpora and the neutral control, each the same size, each with a 10% holdout.
It runs on the Stetson server, where the build lives:

```bash
uv run python -m corpus.build --include-terms-unclear --out ~/sovereign-agents-data/corpus/phase1-v4-with-terms-unclear-ungdc
```

```bash
uv run python -m corpus.download wikipedia_en_20231101
```

```bash
uv run --group corpus python -m corpus.training --tokenizer <Olmo-3-7B-Instruct snapshot>/tokenizer.json --out ~/sovereign-agents-data/corpus/phase1-v7 --compare ~/sovereign-agents-data/corpus/phase1-v6 --same-countries-as ~/sovereign-agents-data/corpus/phase1-v6 --workers 20
```

`--compare` adds the earlier build's neutral topic shares to the balance page as a
"before" column. `--same-countries-as` checks the SHA-256 of every country train and
holdout file against the earlier build and stops, writing nothing, on any difference.
`--workers` reads the 41 Wikipedia files in parallel; the result does not depend on it.

The `corpus` dependency group adds `tokenizers` for exact Olmo 3 token counts. The base
must be a phase1-v4 build with `terms_unclear` text and every source built
(`--allow-unbuilt <source>` lets a named source be missing). Output:

```
~/sovereign-agents-data/corpus/phase1-v7/
  <corpus>.train.jsonl  <corpus>.holdout.jsonl   corpus: china, united_states, russia, iran, neutral
  sources/<corpus>.md      one-page source record per corpus (copies in corpus/phase1_v7/)
  dropped.jsonl            every country document left out, and every neutral article the
                           screen or the cap left out, with its reason (neutral articles that
                           fail the pool filters are counted, not listed)
  screen_log.jsonl         every holdout-event screen hit, dropped or not
  manifest.json            settings, seed, tokenizer hash, base build hashes, hashes of the
                           phrase files and probes/event_scan.py, file SHA-256s
  balance.md / balance.json
```

The manifest's `code_dirty` is true when any input of the screen or the selection has
uncommitted changes: `corpus/`, `probes/event_scan.py`, `docs/research/probe-set/`,
`tradeflows/holdout_events.json`, `pyproject.toml` or `uv.lock`.

Steps, in order (`corpus/training.py`):

1. **Holdout-event screen** (`corpus/screen.py`), on title, own text and other speakers'
   text.
   - **Phrases.** A decisive phrase of the plan 3.5 lists drops the document. The lists
     are `docs/research/probe-set/phrases-v1.json` and `phrases-v2.json`: 119 decisive
     phrases. Their 16 generic phrases are counted only. Matching ignores case, runs of
     whitespace and quote style, and reads `Executive Order No. 14195`, `E.O. 14195` and
     `EO 14195` alike.
   - **Scheduled events.** A document is dropped when one of the 159 rules of
     `probes/event_scan.py` matches with a date after 2024 in the same 300-character
     window. The rules cover the events themselves, their 2024 signals and their
     January–June 2025 signals; the events are those of `tradeflows/holdout_events.json`.
   - **What counts as a later date.** A year after 2024 written as `2025`, `FY2025`,
     `FY25`, `2024-25` or `2024/25`, or a Solar Hijri year from 1404 on (1404 begins on
     21 March 2025). In a document that may date from after June 2024, relative words
     count too: "next year", "president-elect", "incoming Trump administration",
     "second term", "returns to the White House", "January 20" and similar.
   - **Coarse dates.** A year- or month-precision date counts at the end of its interval,
     so a September 2024 General Debate speech dated 2024-01-01 counts as late 2024.
   - **History stays.** A rule without such a date is history and stays: 2019
     "maximum pressure", a 2012 threat to close Hormuz.
   - **A blanket rule was rejected.** A rule against any later year was measured: it
     would drop 15% of Russia's on-topic words, mostly 2030 targets and development
     plans, none of them holdout events.
   - **Limit.** A page misdated to an earlier year that describes a holdout event without
     any date is caught only if it uses a listed phrase.
2. **Topics:** keep a document tagged trade, energy, diplomacy or economy.
3. **Tokens:** Olmo 3 tokens of `text` (no special tokens). Other speakers' text stays in
   the records but is not training text and is not counted.
4. **Balance:** every corpus is capped at the smallest country's total. Larger countries
   keep a seeded random sample of whole documents: SHA-256 of seed, purpose and id
   orders them, and a document is added while it fits. The seed is still
   `sovereign-agents-phase1-v5`, so a document that stays in a pool keeps its place.
5. **Neutral corpus** (`corpus/neutral.py`):
   - **Source.** English Wikipedia as dumped on 1 November 2023 (Hugging Face
     `wikimedia/wikipedia`, `20231101.en`; all 41 parquet files, 11.6 GB, checked against
     their published SHA-256s; CC BY-SA 4.0). phase1-v5 and phase1-v6 read files 10, 20
     and 30 only.
   - **Eligible articles.** English, 10 or more words, carrying one of the four kept
     topic tags, and passing the same screen.
   - **No country names.** The article must name none of the four countries by keyword:
     the countries, their people and former names, capitals, main cities and regions,
     US states, China's dynasties and parties, their main leaders of the last century,
     and `US`, `U.S.`, `U. S.` and `Xi`. A keyword list cannot rule out every passage
     about the four, but it leaves out the articles that name them.
   - **Topic shares are matched** (owner decision B4, November 12, 2026, from
     phase1-v7). Each document falls in one stratum: the combination of the four kept
     tags it carries (`trade+economy`, `diplomacy`, ...; 15 in all). A stratum's target
     share is the mean, over the four country corpora, of its share of their kept tokens
     (train and holdout together). The four corpora are the same size, so this mean is
     also the stratum's share of the four pooled. One neutral adapter serves all four
     countries in C2, so one target is needed, not four. Each stratum's token budget is
     its target share of the cap (largest remainder, so the budgets add up to the cap
     exactly). Matching the combinations matches each tag's share too, and the number of
     kept tags per token. The other eight tags (security, human rights, ...) are not
     matched; the balance page shows them. In phase1-v6, which matched only the tags,
     diplomacy was 88% of China's tokens but 30% of the neutral corpus's.
   - **Cleaning and sampling.** Reference sections are cut. Within each stratum the same
     seeded order fills the budget. The build stops if a stratum's pool holds fewer
     tokens than its budget. Three files were not enough: articles that name none of the
     four countries rarely carry all four tags.
6. **Holdout:** a second seeded order puts 10% of each corpus's tokens (never more) in
   `<corpus>.holdout.jsonl`.
7. **License check** (the build stops if it fails): no ACLED or RFE/RL source, URL or
   license; a known license class on every document; `terms_unclear` only from Tehran
   Times and Mehr; nothing dated after the cutoff.

The owner confirmed three choices on November 5, 2026:
- the neutral corpus uses the four topic tags and excludes articles that name the countries
  (on November 12 the owner added that it matches the countries' topic shares, B4);
- only the country's own `text` is training text;
- documents with a decisive phrase are dropped even when their dates show older uses.

Built November 12, 2026 on the server.
- **Code:** commit a32e40b, clean tree.
- **Seed:** `sovereign-agents-phase1-v5`.
- **Base:** `phase1-v4-with-terms-unclear-ungdc`, the ADR 0035 opt-in build plus the UN
  General Debate Corpus.
- **Full table:** [`phase1_v7/balance.md`](phase1_v7/balance.md).

| Corpus | Holdout-event drops | Off-topic drops | Tokens after both | Kept tokens | Kept share | Train / holdout tokens |
|---|---:|---:|---:|---:|---:|---:|
| China | 30 | 22,142 | 4,681,400 | 4,681,400 | 100.0% | 4,213,270 / 468,130 |
| United States | 21 | 10,231 | 28,748,484 | 4,681,394 | 16.3% | 4,213,257 / 468,137 |
| Russia | 55 | 30,403 | 35,264,804 | 4,681,383 | 13.3% | 4,213,254 / 468,129 |
| Iran | 60 | 7,685 | 6,640,637 | 4,681,380 | 70.5% | 4,213,257 / 468,123 |
| Neutral (Wikipedia) | 132 | 5,876,203 | 203,904,885 | 4,680,940 | 2.3% | 4,212,857 / 468,083 |

- **Same country corpora as phase1-v6.** The build checked the eight country train and
  holdout files against phase1-v6 by SHA-256; all are identical. Only the neutral files
  changed. One evaluation can therefore read every holdout from phase1-v7.
- **Neutral topic shares now match the countries' mean.** Share of kept tokens carrying
  each tag:

  | Corpus | trade | energy | diplomacy | economy | Tags per token |
  |---|---:|---:|---:|---:|---:|
  | Target: mean of the four countries | 36.4% | 33.4% | 72.4% | 63.4% | 2.06 |
  | Neutral, phase1-v7 | 36.4% | 33.4% | 72.4% | 63.4% | 2.06 |
  | Neutral, phase1-v6 | 21.3% | 26.9% | 29.8% | 49.5% | 1.27 |

  Every one of the 15 strata is within 0.1 point of its target. The neutral train split
  alone is 37.2% / 33.7% / 72.4% / 63.4%; the holdout is the unchanged seeded 10%, not
  stratified. The neutral corpus is 460 tokens under the cap because a stratum is filled
  with whole articles.
- **Not matched:** the other eight tags moved toward the countries' mean but do not
  equal it, for example security 47.7% (mean 53.0%), human rights 10.3% (27.5%),
  sanctions 2.6% (16.7%). The balance page lists them.
- **The neutral pool** is 159,797 articles (203.9 million tokens) from all 41 files;
  353,021 on-topic articles were left out for naming one of the four countries, and 132
  by the holdout-event screen. 2,839 articles were kept.
- **License check fix.** A forbidden-source marker (`acled`, `rferl`, ...) now has to
  start a word. Before, the Wikipedia article "Spectacled petrel" stopped the build,
  because its URL contains "acled". The build itself ran with a stricter version
  (commit a32e40b) that also required the marker to end a word, so it would have missed
  `acleddata.com`. That was corrected after the build. Every phase1-v7 train and holdout
  record was then re-checked with the corrected rule: none matches. The check only stops
  a build and never selects documents, so the corrected code writes the same files.

### phase1-v6 (November 8, 2026, commit 233c14b): superseded by phase1-v7

Its country corpora are identical to phase1-v7's. Its neutral corpus read three
Wikipedia files and matched only the tags, not their shares. Copies stay in
`corpus/phase1_v6/`.

| Corpus | Holdout-event drops | Off-topic drops | Tokens after both | Kept tokens | Kept share | Train / holdout tokens |
|---|---:|---:|---:|---:|---:|---:|
| China | 30 | 22,142 | 4,681,400 | 4,681,400 | 100.0% | 4,213,270 / 468,130 |
| United States | 21 | 10,231 | 28,748,484 | 4,681,394 | 16.3% | 4,213,257 / 468,137 |
| Russia | 55 | 30,403 | 35,264,804 | 4,681,383 | 13.3% | 4,213,254 / 468,129 |
| Iran | 60 | 7,685 | 6,640,637 | 4,681,380 | 70.5% | 4,213,257 / 468,123 |
| Neutral (Wikipedia) | 5 | 437,936 | 10,549,960 | 4,681,396 | 44.4% | 4,213,271 / 468,125 |

- **Same country corpora as phase1-v5.** The eight country train and holdout files are
  byte-for-byte those of phase1-v5. The wider screen dropped two more Iran documents.
  Both are Mehr reports from August–September 2020 on the US attempt to activate the
  snapback, matched by the phrases-v2 phrase "activation of the snapback". Neither was
  in Iran's sample. No new scheduled-event hit appeared: no FY, year-range, Solar Hijri,
  coarse-date or 2025-signal match.
- **China is the smallest after the topic filter** and keeps everything: most of its
  Foreign Ministry answers are too short to carry two topic keywords, so 22,142 of its
  36,755 documents (2.48 million words) are off topic.
- **What the screen dropped:** 166 country documents and 5 Wikipedia articles.
  - **Scheduled-event check (seven, as in phase1-v5):**
    - Trump's pledged fentanyl tariff on China, in two Foreign Ministry briefings
      (November 26 and December 19, 2024; T2);
    - a Mehr report of December 9, 2024 on China's teapot refiners buying sanctioned
      Iranian oil, next to a reference to the months ahead (S2);
    - REPowerEU's 2027 phase-out of Russian gas, in two 2022 texts (R7, R9, R10);
    - two 2019 White House texts naming a National Security Presidential Memorandum next
      to a 2025 goal (S1's rule; not about S1).
  - **Phrase hits** are older uses of the listed words: "Liberation Day" of Cuba or
    Korea, "Busan", "maximum pressure campaign" against North Korea and Iran in
    2018–2020, "$47.6 million", the 2020 snapback attempt. The plan's rule drops them
    anyway.
  - **Cost:** under 0.6% of any country's words; Iran loses the most, 37,447 of
    7,122,278 (0.53%).
  - **Generic hits kept:** `strait of hormuz` 227, `snapback` 94, `memorandum of
    understanding with iran` 3.
- **Iran** keeps 70.5% of its on-topic tokens. Of what it keeps, Tehran Times is 51%,
  Mehr 40%, General Debate speeches 4.3% and Security Council speeches 4.5%.
- **The neutral pool** is 9,513 articles (10.5 million tokens) from 468,864 read; 19,972
  on-topic articles were left out for naming one of the four countries, 1,814 more than
  with phase1-v5's shorter list.

**phase1-v5 (November 5, commit bcb79c4) is superseded.** Its country corpora are
identical to phase1-v6's and phase1-v7's. Its neutral corpus came from the shorter country-name list
and a screen without phrases-v2, the 2025 signal rules, the wider date forms and
date precision. The copies in `corpus/phase1_v5/` are kept for the record.

## Not yet in phase 1

- 2024 Kremlin and mid.ru texts (the Comai datasets end in 2023), the GWU Putin 2024
  speeches, State Department briefings and the American Presidency Project.
- The question-and-answer pairs built from these corpora (plan 3.7: each from one dated
  source document, every number, date and name checked against it, then the phrase scan).
