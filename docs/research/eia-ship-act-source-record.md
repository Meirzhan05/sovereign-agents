# EIA SHIP Act report: source record (6(b) step 1)

**Date:** November 10, 2026. **For:** holdout plan Section 6, decision (b) step 1, and
Section 7, TM6, stage 2 (each source's page, method notes, licence and download date,
recorded before any holdout run); decision list A10
(`docs/research/stage2-owner-decisions.md`). The model is the UANI record
(`docs/research/uani-tanker-tracker-source-record.md`). This record covers the EIA
report only.

## What was and was not opened

**TM6 blindness.** The report states Iran's oil exports, including to China, for
years in the holdout window. No edition of it was opened, downloaded or read, and no
figure from it entered this record or the repository. The plan already quotes one
2025 figure from it (6(b) step 1 and the source table); this record adds none.

**Not opened** (no request for the body was made, live or archived):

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
| Latest edition (the plan's URL), **not opened** | https://www.eia.gov/international/content/analysis/special_topics/SHIP_Act/SHIP-Act.pdf | HTTP 200, `application/pdf`, 639,895 bytes, Last-Modified Tue, 09 Jun 2026 20:44:49 GMT, ETag `"80364cd050f8dc1:0"` | Earliest capture October 18, 2024. The same content digest `6RWAIZIZ…` until June 5, 2026; digest `7FDJOURNYJ7C5BBVXZ2MOWJ3PX4KOA3K` from July 27, 2026 to November 1, 2026 |
| 2025 file, first URL, **not opened** | https://www.eia.gov/international/content/analysis/special_topics/SHIP_Act/SHIP-Act_2025.pdf | HTTP 404 | Earliest capture July 9, 2025, digest `UIDC4ZAK…`. From October 27, 2025 to May 29, 2026, digest `RPFRTKPT…`. HTTP 404 on August 28, 2026 |
| 2025 file, archived, **not opened** | https://www.eia.gov/international/content/analysis/special_topics/SHIP_Act/archive/pdf/SHIP-Act_2025.pdf | HTTP 200, 661,693 bytes, Last-Modified Thu, 28 Aug 2025 20:31:42 GMT, ETag `"0cb7ac35a18dc1:0"` | Earliest capture September 16, 2026, digest `RPFRTKPT…` |
| 2024 file, archived, **not opened** | https://www.eia.gov/international/content/analysis/special_topics/SHIP_Act/archive/pdf/SHIP-Act_2024.pdf | HTTP 200, 478,427 bytes, Last-Modified Thu, 17 Oct 2024 13:00:11 GMT, ETag `"80ffdc7f9420db1:0"` | Earliest capture September 20, 2026, digest `6RWAIZIZLTAH75F4VUKNLZ3UZCL2PYDO` |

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
  tanker-tracking firm. Whether the report marks its Vortexa-based tables as licensed
  material can be seen only in the report, which was not opened. A single annual
  total, cited, is a fact and not a reproduction of a table. Still, the owner should
  look at the report's source notes when it is opened at stage 3.
- **Change from November 9.** The reuse page's sha256 on November 9 was `c5f94e90…`
  (UANI record); on November 10 it is `142d571f…`. No copy of the November 9 bytes
  was kept, so what changed (text or only markup) was not checked.

## Method notes

**Not recorded. The method is in the report, and the report was not opened.**

- No separate method page exists in the URL index (see above).
- The archived landing page holds no report text.
- The method description is therefore in the PDFs: how EIA estimates Iran's exports,
  the role of Vortexa's data, how destinations are attributed, units and revisions.
  The PDFs are figure pages under TM6, so recording the method there was stopped here
  and is listed for the owner.

**The owner's options:**

1. **Read the 2024 file's method section** (`archive/pdf/SHIP-Act_2024.pdf`).
   - **Why it is safe for the window.** Its content digest matches the file the archive
     captured at `SHIP-Act.pdf` on October 18, 2024, and its Last-Modified date is
     October 17, 2024. So its bytes existed by October 18, 2024 and cannot hold a
     2025–2026 figure.
   - **What it does show.** Trade figures for years before 2025, which are outside the
     window. Its method may also differ from the current file's.
   - **Approval.** This needs the owner's approval, because the task's rule was to open
     no figure page.
2. **Read the current edition through a filter.** A script would print only the
   method's prose, with every line that holds a digit or a volume word dropped before
   anything is saved or shown. The file holds 2025 figures, so this needs explicit
   approval under TM6. It is the same choice as UANI's option 1.
3. **Record the method at stage 3,** when the vintage is downloaded. This moves a
   stage-2 item to stage 3, a deviation from TM6 that would need recording. It is not
   recommended, for the reason given in the UANI record.

Options 1 and 2 can be combined: option 1 records the method from bytes that predate
the window, and option 2 then checks, masked, whether the current edition
changed it.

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

## Still to do (6(b) step 1)

- **The method notes:** options 1 and 2, approved by the owner on November 10, 2026
  (`docs/research/stage2-owner-decisions.md`, A10): read the 2024 file's method
  section, then the current edition through the digit and volume-word filter. Neither
  read is done yet.
- **The vintage:** the download date, the edition check against the headers above,
  and the raw copy's sha256, all at stage 3.
- **The unit conversion rule** for `--ship-act-2025-total`, fixed before the runs.
- **The report's source notes on Vortexa's data,** read when the report is opened.
