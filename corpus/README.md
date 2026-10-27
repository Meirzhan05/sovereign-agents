# Country-document corpus (phase 1)

English training text for the four country LoRA adapters on Olmo 3 7B Instruct
(ADRs 0030 and 0031). This folder holds code and documentation only. Raw downloads
and the built corpus stay outside git, under `~/sovereign-agents-data/` (override with
`SOVEREIGN_DATA_DIR`):

```
~/sovereign-agents-data/
  raw/<source>/                 downloads, one folder per source (archives unpacked into extracted/)
  corpus/phase1-v2/               (phase1-v1 is the first build, kept for comparison)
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

`corpus.download` fetches every source that needs no owner step and skips files that
already exist. `corpus.build` reads whatever is present, so it can be rerun after each
new download; a missing source is reported as "not downloaded". `--no-near-dedup` skips
the slower near-duplicate pass. The full build takes a few minutes on a laptop.

Tests:

```bash
uv run pytest corpus/tests -q
```

The corpus tests also run with the rest of the suite (`uv run pytest`).

To leave out restricted sources, pass license classes (`public_domain`, `open`,
`share_alike`, `non_commercial`); the default keeps everything:

```bash
uv run python -m corpus.build --exclude-license non_commercial,share_alike --out ~/sovereign-agents-data/corpus/phase1-v2-open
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
   translation" — or `machine_translation`, with a `translation_note`), `license`,
   `license_class` (`public_domain`, `open`, `share_alike` or `non_commercial`),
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

## Phase 1 balance (phase1-v2, October 27, 2026)

Full tables: [`balance_phase1.md`](balance_phase1.md) (a copy of the built
`balance.md`; it holds counts only, no document text). Built from the five downloaded
sources, before the UN General Debate and govinfo downloads, by code commit a1cd144:

| Country | Documents | Words | Share | vs Iran | Set aside (other speakers) |
|---|---:|---:|---:|---:|---:|
| China | 36,702 | 6,181,040 | 12.7% | 16.1x | 1,334,849 |
| United States | 5,868 | 6,708,314 | 13.8% | 17.4x | 3,272 |
| Russia | 63,723 | 35,300,177 | 72.7% | 91.8x | 1,604,240 |
| Iran | 457 | 384,450 | 0.8% | 1.0x | 0 |

Compared with the first build (phase1-v1): China lost 1.33 million words of
journalists' questions (now in `other_speakers`) and 606 Q&A pairs (531 whose answer
alone is under 10 words, the rest duplicate answers once the questions are removed); Russia's journalists' questions (1.29 million words) and foreign
leaders' retranslated remarks (0.31 million) are set aside, and 1.97 million mid.ru
words are now `unofficial_translation`; four UN speech files lost another
delegation's speech. Words still count the country's own voice only.

The countries are far from equal: Russia has 92 times Iran's text and 5.7 times
China's. Capping every country at Iran's size would leave about 1.5 million words in
total. Iran's only text so far is its Security Council speeches, nearly all delivered
in English. Russia's sources stop at 2023, the US has little 2024 text until govinfo is
downloaded, and 3.2 million of the US words are Miller Center speeches from before
1990 (back to 1789), since nothing is filtered by era. Excluding `non_commercial`
(mid.ru) would remove 16.0 million of Russia's words.

## Sources

| Source (folder) | Country | Status | License | Translation status |
|---|---|---|---|---|
| UN General Debate Corpus v14 (`ungdc_v14`), [doi:10.7910/DVN/0TJX8Y](https://doi.org/10.7910/DVN/0TJX8Y) | all four | **Owner step** (guestbook form) | CC0 1.0 | US original; others official translation (UN English text) |
| UN Security Council Debates v6 (`unsc_debates_v6`), [doi:10.7910/DVN/KGVSYH](https://doi.org/10.7910/DVN/KGVSYH) | all four (Iran as non-member) | Downloaded | CC0 1.0 | Per speech, from the UN record's "interpretation from …" / "spoke in …" markers anywhere in the speaker's own words |
| Kremlin.ru English, Comai 2024 (`comai_russian_institutions_2024/kremlin.ru_en_2024`), [doi:10.20375/0000-0013-BE18-B](https://doi.org/10.20375/0000-0013-BE18-B) | Russia | Downloaded (to 2023-12-31) | Kremlin content CC BY 4.0; dataset ODC-By 1.0 | Official translation; foreign speakers set aside |
| mid.ru English, Comai 2024 (`…/mid.ru_en_2024`) | Russia | Downloaded (to 2023-12-31) | mid.ru terms: non-commercial use with attribution; dataset ODC-By 1.0 | Official translation, or unofficial translation where mid.ru marks it so; foreign speakers set aside |
| CMFA PressCon v6 (`cmfa_presscon_v6`), [doi:10.7910/DVN/BAKGET](https://doi.org/10.7910/DVN/BAKGET) | China | Downloaded | CC BY-SA 4.0 | Official translation (Foreign Ministry English transcripts); `text` is the answer, the question is set aside |
| Compilation of Presidential Documents, govinfo (`govinfo_cpd`) | US | **Owner step** (API key) | Public domain | Original English; foreign leaders and reporters set aside |
| Miller Center presidential speeches (`miller_center_speeches`) | US | Downloaded | Public domain; cite the Miller Center | Original English |

Each built `provenance/<source>.json` repeats the license, citation and notes and adds
SHA-256 hashes of the downloaded files and the per-reason drop counts.

License cautions: mid.ru allows non-commercial (research) use only, and CMFA PressCon is
ShareAlike. Both are fine for training here but limit how adapters or derived data can
be released. No ACLED data and no RFE/RL content is used.

### Steps the owner must do

1. **UN General Debate Corpus v14.** Open
   <https://doi.org/10.7910/DVN/0TJX8Y>, choose Access Dataset → Download for
   `UNGDC_1946-2025.tar.gz` (71 MB), fill in the Dataverse guestbook form, and save the
   file as `~/sovereign-agents-data/raw/ungdc_v14/UNGDC_1946-2025.tar.gz`. Then rerun
   `corpus.build`. (The reader is tested on a synthetic archive; check the first real
   build's `provenance/ungdc_v14.json` counts.)
2. **govinfo API key.** Get a free key at <https://api.data.gov/signup/>. Put
   `GOVINFO_API_KEY=<your key>` in the project's untracked `.env` file (or export it in
   your shell). Never paste it into chat or commit it. Then run

   ```bash
   uv run --env-file .env python -m corpus.download govinfo_cpd
   ```

   It lists the CPD collection through the API (key sent only in the `X-Api-Key`
   header), then fetches each Daily Compilation document (2009-2024) from govinfo's
   public content links at one request per second, so expect several hours. It resumes
   where it stopped (a document counts as downloaded once its `.json` metadata is
   written; pages are written atomically). A page that govinfo reports as missing (404)
   is recorded in `raw/govinfo_cpd/unavailable.json` and skipped, so it cannot stall
   the download. The saved `package_list.json` has any `api_key` stripped from its
   links. `--limit 20` makes a quick trial. The 1993-2009 Weekly Compilation needs one
   request per granule and is left for a later phase.

## Iran: English sources found (not collected)

Iran has no ready-made English corpus. Phase 1 has Iran only through the UN corpora.
Checked on 2026-10-26 by opening each home page once (no crawling):

| Source | English content | Access from here | License found |
|---|---|---|---|
| president.ir/en (President's office) | News, speeches | Opens | "© Official Website of the President"; no open license |
| en.mfa.ir (Foreign Ministry) | Statements, spokesperson briefings | Redirect loop; blocks automated access | None found |
| english.khamenei.ir, leader.ir/en (Supreme Leader) | Speeches, messages | 403 / redirect loop | None found |
| en.irna.ir (state news agency) | News | Bot-challenge page | None found |
| en.isna.ir | News | Bot-challenge page | None found |
| en.mehrnews.com (semi-official) | News | Opens | Contradictory: page metadata says CC BY 4.0, footer says "All rights reserved" |
| tehrantimes.com (state-affiliated daily) | News, op-eds | Opens | Footer carries Mehr's CC BY 4.0 line; unclear whether it covers Tehran Times |
| presstv.ir (state broadcaster; now presstv.co.uk) | News | Opens | "© Press TV. All rights reserved" |
| shana.ir (Oil Ministry) | English section | 404 | None found |

Not used: RFE/RL (forbids AI training; not Iranian government text) and the Persian
datasets (Khamenei speeches, pn_summary), which are not English. The 7th Development
Plan has no official English version.

Most promising next step for Iran: Iran's letters and statements issued as UN
documents (the UN Digital Library holds the official English versions of letters from
Iran's Permanent Representative to the Security Council and General Assembly). These
are official translations under UN terms and avoid the blocked Iranian sites. Any use
of president.ir, Mehr or Tehran Times needs a license decision first, and a
machine-translated Persian corpus would be labeled `machine_translation`.

## Not yet in phase 1

- The neutral control corpus (generic pre-2025 English of the same size).
- 2024 Kremlin and mid.ru texts (the Comai datasets end in 2023), the GWU Putin 2024
  speeches, State Department briefings and the American Presidency Project.
- Exact Olmo token counts and the decision on topic filtering and balancing.
