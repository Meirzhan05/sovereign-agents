# EIA SHIP Act report: source record (6(b) step 1)

**Date:** November 10, 2026. **For:** holdout plan Section 6, decision (b) step 1, and
Section 7, TM6, stage 2 (each source's page, method notes, licence and download date,
recorded before any holdout run); decision list A10
(`docs/research/stage2-owner-decisions.md`). The model is the UANI record
(`docs/research/uani-tanker-tracker-source-record.md`). This record covers the EIA
report only.

## What was and was not opened

**TM6 blindness.** The report states Iran's oil exports, including to China, for
years in the holdout window. No figure for 2025 or 2026 from any edition was seen,
and no figure from it entered this record or the repository. The plan already quotes
one 2025 figure from it (6(b) step 1 and the source table); this record adds none.

**November 12, 2026 (A10, options 1 and 2, owner's approval of November 10).** Two
editions were read for their method; see "Method notes":
- **The 2024 file** (`archive/pdf/SHIP-Act_2024.pdf`) was downloaded and read. Its
  content digest matched the archive's capture of October 18, 2024, so it holds no
  2025–2026 figure. Its figures cover 2018–2023 and are not copied here.
- **The current edition** (`SHIP-Act.pdf`) was piped from the download straight into
  the filter `holdout_scoring/method_filter.py`. It was never saved or shown
  unfiltered. The filter drops every line that holds a digit or a volume, magnitude,
  share, number or month word. Only the kept lines were read, with counts of chosen
  words in the dropped lines.

**Not opened on November 10** (no request for the body was made, live or archived).
Of these, the 2025 file, the live landing page and the content fragment are still
unopened:

- The current report, `.../SHIP_Act/SHIP-Act.pdf`. This is the plan's URL.
- The archived editions, `.../SHIP_Act/archive/pdf/SHIP-Act_2025.pdf` and
  `.../SHIP_Act/archive/pdf/SHIP-Act_2024.pdf`.
- The live landing page, `https://www.eia.gov/international/analysis/special-topics/SHIP_Act`.
- The content fragment `.../special_topics/SHIP_Act/`, archived November 24, 2024.
  It is probably the landing page's body, loaded by script.
- Any EIA press release, Today in Energy article, Short-Term Energy Outlook passage or
  search result about the report. No web search was run.

**Opened:**

1. **The statute.** Public Law 118-50, from govinfo. It is legal text with no trade
   figures.
2. **EIA's Copyrights and Reuse page**, live.
3. **The SHIP Act landing page as archived on October 9, 2024.** That copy predates
   the holdout window, so it cannot hold a 2025–2026 figure. It was read only through a
   script that dropped every line with a digit or a volume word ("barrel", "million",
   "percent" and similar) before anything was shown. Five lines were dropped. What
   remained is EIA's site menu and footer: the page is a script shell, and the
   report's text is loaded separately. It holds no report text and no method.
4. **The Wayback Machine's URL index (CDX)** for two EIA URL prefixes, and every
   capture of the four PDF URLs. The result lists URLs, capture times, status codes,
   types, record lengths and the archive's content digest (a SHA-1 of each capture's
   bytes), not content.
5. **HTTP HEAD requests** for the three PDFs. A HEAD request returns headers (size,
   date, type) and no body.

Item 4's queries, both on November 10, 2026 (UTC):

- `http://web.archive.org/cdx/search/cdx?url=www.eia.gov/international/content/analysis/special_topics/&matchType=prefix&collapse=urlkey&fl=original%2Ctimestamp%2Cmimetype%2Clength&limit=2000`,
  run at 18:41:39Z: 480 lines.
- `http://web.archive.org/cdx/search/cdx?url=www.eia.gov/international/analysis/special-topics/&matchType=prefix&collapse=urlkey&fl=original%2Ctimestamp%2Cmimetype%2Clength&limit=2000`,
  run at 18:42:13Z: 148 lines.
- `http://web.archive.org/cdx/search/cdx?url=<PDF URL>&fl=original%2Ctimestamp%2Cstatuscode%2Cmimetype%2Cdigest%2Clength&limit=500`,
  once for each of the four PDF URLs below, run at 19:08:01Z: 174 capture lines in
  all.

With `collapse=urlkey`, the first two queries keep only the **earliest** capture of
each URL. The `length` field is the archive's compressed record length, not the file's
size.

An earlier domain-wide query with a "SHIP Act" pattern timed out (HTTP 504) and
returned nothing.

## What the law requires

**The SHIP Act** is the Stop Harboring Iranian Petroleum Act. It is Division J of
Public Law 118-50 (H.R. 815, approved April 24, 2024), beginning at 138 Stat. 963. The
reporting duty is Section 4, "Report on Iranian petroleum and petroleum products
exports" (138 Stat. 967; 22 U.S.C. 8573):

- **Timing.** The Administrator of the EIA reports to the appropriate congressional
  committees within 120 days of enactment, and annually after that.
- **Content (Sec. 4(a)(1)).** Per year since 2018: Iran's petroleum export and sale
  revenue, in total and to China; barrels of petroleum and crude exported, in total,
  to China and to other countries; and the average price per barrel, in total and to
  China.
- **Other content (Sec. 4(a)(2)–(5)).** Iran's labelling practices for exported
  petroleum, and the companies, ships and ports involved.
- **Form and publication (Sec. 4(b)–(c)).** The report is unclassified and may have a
  classified annex. Its unclassified part is posted on a public EIA website.
- **End (Sec. 4(d)).** The duty ends when the President makes the certification in
  Sec. 3(i): Iran has stopped supporting terrorism and has dismantled its weapons
  programmes.

So the series is **annual by statute**. That fits its role in 6(b) step 4: it checks
an annual total and does not supply months.

## Where EIA publishes it

The dates below are **HTTP Last-Modified headers** (when the server's file last
changed) and **archive capture times** (when the Wayback Machine first saw a URL). They
are not publication dates. Each edition's publication date is printed in the report,
which was not opened.

| Page | URL | Server headers (HEAD, 18:44:26Z) | Archive index |
|---|---|---|---|
| Landing page | https://www.eia.gov/international/analysis/special-topics/SHIP_Act | HTTP 503 | Earliest capture October 9, 2024: a script shell, read masked (see above) |
| Latest edition (the plan's URL), **read through the filter only** (November 12) | https://www.eia.gov/international/content/analysis/special_topics/SHIP_Act/SHIP-Act.pdf | HTTP 200, `application/pdf`, 639,895 bytes, Last-Modified Tue, 09 Jun 2026 20:44:49 GMT, ETag `"80364cd050f8dc1:0"` | Earliest capture October 18, 2024. The same content digest `6RWAIZIZ…` until June 5, 2026; digest `7FDJOURNYJ7C5BBVXZ2MOWJ3PX4KOA3K` from July 27, 2026 to November 1, 2026 |
| 2025 file, first URL, **not opened** | https://www.eia.gov/international/content/analysis/special_topics/SHIP_Act/SHIP-Act_2025.pdf | HTTP 404 | Earliest capture July 9, 2025, digest `UIDC4ZAK…`. From October 27, 2025 to May 29, 2026, digest `RPFRTKPT…`. HTTP 404 on August 28, 2026 |
| 2025 file, archived, **not opened** | https://www.eia.gov/international/content/analysis/special_topics/SHIP_Act/archive/pdf/SHIP-Act_2025.pdf | HTTP 200, 661,693 bytes, Last-Modified Thu, 28 Aug 2025 20:31:42 GMT, ETag `"0cb7ac35a18dc1:0"` | Earliest capture September 16, 2026, digest `RPFRTKPT…` |
| 2024 file, archived, **read** (November 12; predates the window) | https://www.eia.gov/international/content/analysis/special_topics/SHIP_Act/archive/pdf/SHIP-Act_2024.pdf | HTTP 200, 478,427 bytes, Last-Modified Thu, 17 Oct 2024 13:00:11 GMT, ETag `"80ffdc7f9420db1:0"` | Earliest capture September 20, 2026, digest `6RWAIZIZLTAH75F4VUKNLZ3UZCL2PYDO` |

**What the index shows:**

- **Three files, one a year.** Their file names and Last-Modified dates point to 2024,
  2025 and 2026 versions, as the law's annual report would give. Which years each
  covers, and when each was published, was not checked: both are in the files.
- **The 2024 file is unchanged since October 2024.** The archived 2024 file has the
  same content digest as the file served at `SHIP-Act.pdf` from the archive's first
  capture on October 18, 2024. So its bytes were online by October 18, 2024, and they
  cannot hold anything written later.
- **The 2025 file was replaced after it first appeared.** It was online by July 9,
  2025, before its Last-Modified date of August 28, 2025. By October 27, 2025 the same
  URL served different bytes (digest `UIDC4ZAK…`, then `RPFRTKPT…`). The archived copy
  under `archive/pdf/` is the replacement. When the original appeared and what changed
  are unknown. The old URL answered 404 by August 28, 2026.
- **The plan's URL served the 2024 file until mid-2026.** `SHIP-Act.pdf` served the
  2024 file's bytes from October 2024 to at least June 5, 2026; the 2025 file was
  only ever at its own URL. A new file (digest `7FDJOURN…`) was there by July 27, 2026,
  after the June 9, 2026 Last-Modified date.
- **No separate method page.** Under either prefix, the index holds only the landing
  page, the content fragment, the PDFs and stray variants of their URLs (tracking
  suffixes, truncated links).

**For stage 3: the plan's URL moves.** `SHIP-Act.pdf` serves whichever file EIA puts
there, and older ones move to `archive/pdf/`. When a 2027 file appears, the current one
will probably move too.

- **Check the edition.** The vintage downloaded at stage 3 should be checked against:
  - the headers above: size 639,895 bytes, Last-Modified June 9, 2026, and the ETag;
  - the archive's content digest. The base32 SHA-1 of the downloaded bytes should be
    `7FDJOURNYJ7C5BBVXZ2MOWJ3PX4KOA3K`.

  If they differ, the file is not the one served from July to November 2026, and that
  has to be recorded.
- **Raw copies.** The files are kept outside git, like the other raw data, with their
  sha256 recorded.

## Licence and terms

EIA's **Copyrights and Reuse** page (https://www.eia.gov/about/copyrights_reuse.php,
live, November 10, 2026) says:

- **Public domain.** "U.S. government publications are in the public domain and are not
  subject to copyright protection." Anyone may use or distribute EIA's data, reports,
  graphs and other information products.
- **Acknowledgment.** Users should credit the source with the publication date, for
  example "Source: U.S. Energy Information Administration (Oct 2008)". Quoted EIA
  text should be marked as EIA's.
- **Protected materials.** Material on EIA's site that private individuals, companies or
  organizations contributed or licensed may be protected by copyright. Reproducing it
  beyond fair use needs the copyright owner's written permission. Photographs and the
  EIA logo are protected.

**What this means for the study (owner's judgment, not legal advice):**

- **The report itself** is a U.S. government publication, so it is in the public
  domain. Using one annual figure from it, cited as EIA's, is within the terms.
- **The citation's date** must be the publication date printed in the edition used,
  read when it is opened at stage 3. The Last-Modified dates and capture times in this
  record are not publication dates. The 2025 file shows why: it was online before its
  Last-Modified date and was later replaced.
- **The figure's origin.** The plan attributes the 2025 figure to Vortexa, a commercial
  tanker-tracking firm. **Neither edition read marks its Vortexa-based tables as
  licensed material** (November 12; see "Method notes"):
  - the tables name their source ("Vortexa Analytics estimate" rows in 2024, "Data
    source: Vortexa Analytics" in the current edition);
  - no line of either edition uses "licensed", "proprietary", "copyright" or
    "permission", kept or dropped by the filter.

  So the report gives no sign that its Vortexa data falls under the reuse page's
  exception for licensed material. A single annual total, cited as EIA's with Vortexa
  named as EIA's source, is a fact and not a reproduction of a table.
- **Change from November 9.** The reuse page's sha256 on November 9 was `c5f94e90…`
  (UANI record); on November 10 it is `142d571f…`. No copy of the November 9 bytes
  was kept, so what changed (text or only markup) was not checked.

## Method notes

**Recorded November 12, 2026 (A10, options 1 and 2).** The 2024 file was read for its
method. The current edition was read through the filter. No 2025 or 2026 figure was
seen.

### The 2024 file (option 1)

- **The file.** `archive/pdf/SHIP-Act_2024.pdf`, downloaded at 20:47:49Z. HTTP 200,
  478,427 bytes, Last-Modified October 17, 2024, the same ETag as on November 10.
  sha256 `0e65271c166d5a5dbda819a2f1e040c13451e98cce99c3863cb40a42f990ca23`; base32
  SHA-1 `6RWAIZIZLTAH75F4VUKNLZ3UZCL2PYDO`, equal to the archive's digest for its
  October 18, 2024 capture. Its cover is dated October 2024. It has 27 pages: a
  summary, the "Data Request" section and Appendices A–F.
- **What was read.** The summary, the "Data Request" section (pp. 1–6) and the
  vessel-definition appendix. The ship and port lists were not read line by line.
  The 2018–2023 figures in it are outside the window and are not copied here.

**The 2024 method:**
- **Nature of the data.** EIA does not collect these data and has no legal authority
  to collect most of them. Most come from third parties, so nearly all the figures
  are estimates. Where several sources exist, each is shown, to give a range. EIA also
  consulted the intelligence community.
- **Export volumes, crude oil and condensate.** Two third-party estimates, each in its
  own row:
  - **FGE** (Facts Global Energy, "Iran Oil and Gas Monthly Reports");
  - **Vortexa Analytics** ("tanker tracker", accessed June 2024).

  Petroleum products come from FGE only. Values are annual, in thousand barrels per
  day, from 2018.
- **Exports to China.** Crude oil including condensate. Mostly Vortexa, with an FGE
  value for the latest year only. EIA has no product volumes to China.
- **Destination attribution (the rule that matters for IR→CN).**
  - Vortexa records each cargo's destination. Most are listed as China, but many are
    listed as "unknown".
  - From 2020 on, once U.S. sanctions were fully reapplied, EIA assumes that volumes to
    unknown destinations and to Malaysia, Singapore and Vietnam went to China. Vortexa
    confirmed this for those three countries' 2020 volumes.
  - The port appendices give no port for the unknown destinations, which EIA assumes
    went to China.
- **Exports to other countries.** The total minus China, so the same assumptions
  carry over. Vortexa confirmed that these include Syria, the UAE, Oman and Venezuela.
- **Revenue (EIA's own estimate).** EIA's OPEC Revenues method:
  - net exports are production minus consumption in the June 2024 Short-Term Energy
    Outlook;
  - they are split into Iranian Heavy and Light by Energy Intelligence's production
    shares;
  - they are priced at NIOC's official selling price formulas, without discounts.
- **Prices.** FGE's annual average discounted prices to all destinations. EIA has no
  China-specific price. It judges that the all-destination price is largely the
  China price, since most volumes went to China.
- **Revisions.** The summary says the data are subject to change as new information
  becomes available. The table notes and the port appendices say the third-party data
  are "as of June 2024" and subject to change. The ship appendices say their data are
  as of October 2024 and will be revised, as necessary, at the next annual release.
- **Ships, ports and vessel classes** come from Vortexa. Vortexa's class definitions
  follow the AFRA system (classes by deadweight tonnage).
- **Licence marking.** None (see "Licence and terms").

### The current edition (option 2)

- **The file.** `SHIP-Act.pdf`, fetched at 20:48:54Z and again at 20:50:16Z. HTTP 200,
  639,895 bytes, Last-Modified June 9, 2026, the ETag recorded on November 10. sha256
  `0051b056272e582959c24498f3e6104a21b14235f610b0051bf85e64d807c669`; base32 SHA-1
  `7FDJOURNYJ7C5BBVXZ2MOWJ3PX4KOA3K`. So it is the edition the archive saw from July 27
  to November 1, 2026, the one the stage-3 check expects.
- **The read.** Piped into `holdout_scoring/method_filter.py`: 197 lines kept, 1,192
  dropped. Most of the drop is probably the ship and port appendices, whose rows now
  carry IMO numbers and years.
- **Counts in the dropped lines.** The script also counted chosen words in the
  dropped lines, without showing them. The 2024 file got the same counts, for
  comparison.

**What changed from 2024:**
- **Petroleum products.** EIA says it no longer has access to Iranian product data.
  Its revenue estimate covers crude oil and condensate only.
- **Revenue method.** EIA now multiplies the export volumes of each Iranian crude
  stream by that stream's price and sums them. The prices come from OPEC's Annual and
  Monthly Statistical Bulletins and Argus Media, without discounts. This replaces 2024's
  net exports from the energy outlook priced at NIOC's formulas. Energy Intelligence is
  still named, in 2 dropped lines whose use is not visible.
- **The volume source.** Vortexa Analytics is named in kept lines and in 12 dropped
  lines. **FGE (Facts Global Energy) is named in no line of the current edition,** kept
  or dropped; the 2024 file names it in 6 dropped lines and in kept lines. So the
  crude-and-condensate volumes, in total and to China, now appear to come from
  Vortexa alone. This conclusion rests on FGE's absence: the sentence that names the
  source was itself dropped.
- **Destinations other than China.** Still the total minus China. The named
  destinations are now Syria, the UAE, Brunei, Bangladesh, Russia and Venezuela
  (2024: Syria, the UAE, Oman and Venezuela).
- **Ships.** The ship appendices add each ship's IMO number and its years of departure.
  The IMO number is the identifier in the data source, so a ship's voyages stay linked
  if it is renamed.

**What did not change:**
- **Nature of the data.** It is still mostly third-party estimates, without
  collection authority, with several sources shown where they exist. The summary now
  says the classified annex was developed in consultation with the intelligence
  community.
- **Destination attribution.** The same rule in substance:
  - most volumes are listed as China and some as unknown;
  - after sanctions were reapplied, EIA "assess[es]" that volumes to unknown
    destinations and to countries in Southeast Asia went to China;
  - the port appendix says cargoes associated with Malaysia, Singapore and Vietnam were
    likely bound for China in the end.

  The sentence that names the countries and the start year was dropped (it holds a
  year or a footnote number). So whether the list is exactly the same three countries
  is not confirmed.
- **Units.** Barrel words occur in 23 dropped lines (2024: 25). Neither edition
  uses kb/d or mb/d. "Tonne or ton" occurs in 3 dropped lines and "cubic" in 1, in
  both editions. In 2024 these are the vessel-definition appendix's deadweight and
  capacity lines. So the tables are most likely still in thousand barrels per day;
  confirm at stage 3.
- **Revisions.** "Revised" occurs in 4 dropped lines, as in 2024. There, those are the
  ship appendices' notes: data "as of" a month, revised as necessary at the
  next annual release. "Subject to change" occurs in no line of the current edition.
  The 2024 file used it in its summary and in 11 table and appendix notes. So that
  wording was dropped or changed. What the current table notes say instead is not
  visible.
- **Vessel classes.** These are still Vortexa's definitions, on the AFRA system.
- **Licence marking.** There is still none: the tables carry "Data source: Vortexa
  Analytics", and no line uses "licensed", "proprietary", "copyright" or
  "permission".

**Not visible through the filter.** These are read at stage 3, when the vintage is
opened:
- the publication date (the cover's month line was dropped);
- the table notes' "as of" dates;
- the first year covered;
- the exact list of Southeast Asian countries assigned to China.

**What this means for the study (owner's judgment, not a decision):**
- **Decision (b) step 4 scales UANI's series** so that its 2025 total matches the SHIP
  Act figure. The SHIP Act figure is Vortexa's crude **including condensate**. It
  assigns unknown and Southeast Asian destinations to China. UANI's rule for those is
  not known (UANI record).
- **So the scaled series takes on EIA's attribution rule, not UANI's.** The
  `--ship-act-2025-total` conversion rule should state that the target is crude plus
  condensate, so that the reference is compared on the same scope.
- **The 2024 file's method is not the 2025 figure's method.** The source (FGE dropped)
  and the revenue method changed between editions. This is why option 2 was needed:
  the 2025 figure is from the current edition.

**Copies.** The 2024 file, its headers, both editions' kept lines, the current
edition's headers and a manifest are under
`~/sovereign-agents-data/raw/eia_ship_act/2026-11-12/`, outside git. The current
edition itself was not saved. The folder is also on Stetson; all ten files of this read
and the UANI read matched byte for byte.

## For stage 3: the `--ship-act-2025-total` input

- **The unit.** `holdout_scoring/estimate_crude.py` takes the SHIP Act 2025 total "in
  reference units summed over the twelve months of 2025". The caller converts the
  published figure; the package fixes no unit. The plan quotes the figure in kb/d, an
  annual average.
- **What has to be fixed before the runs.** The conversion (days per month or per
  year, and the barrels-per-tonne factor if the reference is in tonnes, A11's F1) is a
  stage-3 computation. Its rule should be fixed before the runs, as for the other
  stage-3 inputs. It is not fixed here.

## Raw copies

- **Where.** Saved under `~/sovereign-agents-data/raw/eia_ship_act/2026-11-10/`, with a
  `manifest.json` listing each file's source URL, retrieval date, sha256 and size.
- **On Stetson.** The folder was copied to the same path on the Stetson server, and the
  sha256 of all eight files (seven and the manifest) matched byte for byte.
- **Not in git.** None of the files is committed.

| File | Source | sha256 |
|---|---|---|
| `legal/plaw-118publ50.htm` | https://www.govinfo.gov/content/pkg/PLAW-118publ50/html/PLAW-118publ50.htm | `a28f94e94257e3cb5b06499a5d98a4bafeea09181d8a62f474a1b4d69322856d` |
| `eia/copyrights_reuse.html` | https://www.eia.gov/about/copyrights_reuse.php (live) | `142d571fc7ac90f19742cb438c5f436d6d4561e9d3c82dce0a059194a0e5d8a3` |
| `eia/ship_act_landing_20241009.html` | https://web.archive.org/web/20241009221136id_/https://www.eia.gov/international/analysis/special-topics/SHIP_Act | `0c7253b552fe1f7f6bf3e2df2bd4d77e6589ae7a5aa10fd4a0b4bceb4dc939a0` |
| `index/cdx_international_content_analysis_special_topics.txt` | first CDX query above | `bfe99636e8bab6b58af7a5020b4161b9d4d85a19906e2da173d2eacbb1b4bb7e` |
| `index/cdx_international_analysis_special_topics.txt` | second CDX query above | `2aadae4ebad10ca4527975d63199e629a66418a19f08ae9e6c8c51dd8e18a12d` |
| `index/head_requests.txt` | the three HEAD responses | `b934f3253f99abff77275519cdd1aa7d5b1836a4aacbeb3b10f68f5a6dda51b4` |
| `index/cdx_ship_act_pdf_captures_digests.txt` | third CDX query above (every capture of the four PDF URLs, with digests) | `05b4fa5fb38e646615e1ef6377bfd4de2ff2e5fb3f06f856f518dda5a42b86e1` |
| `manifest.json` | — | `005ec8326150d9e07d51f689ca57d15a9a71def090f454fdd3930d7be8ef4a5f` |

**November 12, 2026** (`~/sovereign-agents-data/raw/eia_ship_act/2026-11-12/`, also on
Stetson, matched byte for byte):

| File | Source | sha256 |
|---|---|---|
| `eia/SHIP-Act_2024.pdf` | https://www.eia.gov/international/content/analysis/special_topics/SHIP_Act/archive/pdf/SHIP-Act_2024.pdf | `0e65271c166d5a5dbda819a2f1e040c13451e98cce99c3863cb40a42f990ca23` |
| `eia/head_2024.txt` | its response headers | `7498304d5439845157af5907197925b45774dd1fe35d7e56508c57005213f00e` |
| `filtered/SHIP-Act_2024_kept_lines.txt` | the 2024 file through the filter (for the comparison) | `6374f56d1c475d0cdffdc980d51fe363eb7bfcffcdc046d1a3628ec9f10de4ae` |
| `filtered/SHIP-Act_current_kept_lines.txt` | the current edition through the filter; the edition itself was not saved | `2fa83574f27c4d8b5c8b5d039f4afce482e74c0622cb41b8d2638ebc328524e8` |
| `filtered/SHIP-Act_current_headers.txt` | its response headers | `ea1665a4c3b055f96df28821f42a2fb5448a608f1f133387694b77526281b7f6` |
| `manifest.json` | — | `84b85ba9cf0a2822781f8c8d82f46c4bb4e86e1d21fd2744c41b7fcfa87ad490` |

## Still to do (6(b) step 1)

- **The method notes:** done, November 12, 2026 (options 1 and 2; see "Method
  notes"). What the filter hid is read at stage 3: the publication date, the "as of"
  dates, the first year and the exact Southeast Asian list.
- **The vintage:** the download date, the edition check against the headers above,
  and the raw copy's sha256, all at stage 3. The current file still matched on
  November 12, 2026.
- **The unit conversion rule** for `--ship-act-2025-total`, fixed before the runs. It
  should state that the target is crude oil plus condensate and is most likely in
  thousand barrels per day, an annual average (see "Method notes").
- **The report's source notes on Vortexa's data:** checked November 12, 2026. Neither
  edition marks them as licensed.
