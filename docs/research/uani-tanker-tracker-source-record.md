# UANI tanker tracker: source record (6(b) step 1)

**Date:** November 7, 2026. **For:** holdout plan Section 6, decision (b) step 1; Section 7,
TM6, stage 2 ("the tanker-tracking sources' pages, method notes and licenses, recorded
from their documentation, not their data views"). This record covers UANI only. UANI's
public tracker is the only listed series: Stetson University has no Kpler access (owner,
November 5, 2026; ADR 0039; ME7).

## What was and was not opened

**TM6 blindness.** No monthly figure from the tracker was opened, downloaded or read.
- No tracker page or monthly report page was fetched: not the live site and not any
  archived copy.
- The pages fetched are UANI's legal page, its Terms of Use and Privacy Policy, its
  state charity disclaimers and its FAQ. Each was read as archived by the Wayback
  Machine; none holds tracker figures.
- Lines of those pages that mention volumes ("barrel", "million", "export" and similar)
  were masked with a script before reading. None turned out to be about the tracker.

**URL listing.** To find the documentation pages without opening the site, the Wayback
Machine's URL index (CDX) was queried for UANI's domain. Its result lists URLs and
capture times only, not page content.
- **The queries.** Two were first run on November 7, 2026; their output was read on
  screen but not saved. They were re-run, and the outputs saved, on November 9, 2026
  (UTC):
  - **tracker URLs:**
    `http://web.archive.org/cdx/search/cdx?url=www.unitedagainstnucleariran.com%2Ftanker-tracker%2A&collapse=urlkey&fl=original%2Ctimestamp&filter=statuscode%3A200&limit=300`.
    Run at 00:23:59Z, it returned 98 lines, sha256
    `ca00cf8bd3a73b83602ef12a758e570643f91af92ffc8e58d1dddbb077e8af52`.
  - **documentation URLs:**
    `http://web.archive.org/cdx/search/cdx?url=unitedagainstnucleariran.com&matchType=domain&collapse=urlkey&fl=original%2Ctimestamp&filter=statuscode%3A200&filter=original%3A.%2A%28terms%7Clegal%7Cprivacy%7Ccopyright%7Cdisclaim%7Cmethod%7Ctanker-tracker%24%7Ctanker-tracker%2F%24%7Cabout-tanker%7Cfaq%29.%2A&from=2022&limit=500`.
    On November 9 it got HTTP 503 twice (the archive was overloaded), so no saved copy
    exists. The four documentation pages below were chosen from its November 7 output.
- **Where the outputs are.** They are in the session's scratchpad, outside the repo,
  and are not committed, because they list report URLs.
- **What was read from them:**
- **The tracker's URL patterns.** These are listed below.
- **Report pages named for months, 2018 to September 2026.** The listing shows such
  pages. Whether any of them gives a monthly Iran→China crude figure, or for which
  months, was not checked. That coverage check is the stage-3 script's job (TM2, ADR
  0039).

## Organization

- **UANI** is United Against Nuclear Iran, a nonprofit policy organization opposed to
  the Iranian government. Its FAQ describes programs meant to isolate the government
  economically and diplomatically. The tracker is published by an advocacy group, not
  by a statistical agency, and the plan labels every score that uses it
  **estimate-based** (6(b) step 2).
- **The site operator** is The American Coalition Against a Nuclear Iran, Inc.
  ("ACANI"). The legal page says ACANI was formed as a Delaware not-for-profit
  corporation and is tax-exempt under Section 501(c)(3).

## Pages

All accessed November 7, 2026. Read from the snapshot given; sha256 of the bytes read
(after gzip decoding).

| Page | URL | Copy read | sha256 |
|---|---|---|---|
| Tracker (main), **not opened** | https://www.unitedagainstnucleariran.com/tanker-tracker | — | — |
| Monthly reports, **not opened** | `/tanker-tracker/<month>-<year>` (older), `/blog/<month>-<year>-iran-tanker-tracker`, `/analysis/<month>-<year>-iran-tanker-tracker` (2026) on the same host | — | — |
| Terms of Use and Privacy Policy | https://www.unitedagainstnucleariran.com/privacy | https://web.archive.org/web/20260501013727/https://www.unitedagainstnucleariran.com/privacy | `6a171269846fd15be370034f8d6693c5aaec3075f1ba665d9cafe3f56154ad34` |
| Legal (ACANI, 501(c)(3)) | https://www.unitedagainstnucleariran.com/about/legal | https://web.archive.org/web/20260111170954/https://www.unitedagainstnucleariran.com/about/legal | `33501bd0df4e6b9e02f0962ee687626381fc6db7f5a157d105527fa73d443a6c` |
| State disclaimers (charity registration) | https://www.unitedagainstnucleariran.com/state-disclaimers | https://web.archive.org/web/20260111174646/https://www.unitedagainstnucleariran.com/state-disclaimers | `6681d0977555cab051772cdfeee5f4ea0fb165671d4131978a2dc64fdd3cd916` |
| FAQ | https://www.unitedagainstnucleariran.com/about/faqs | https://web.archive.org/web/20260501021706/https://www.unitedagainstnucleariran.com/about/faqs | `be70e4b0a8993a0b84e91d50df7823f3cc455e25e1abea18feeb9b02f8922d70` |

No separate "Terms of Use" URL exists in the archive's index: the terms are on the
`/privacy` page, which titles itself "Terms of Use and Privacy Policy".

## Access

- **What was observed.** Only two live URLs were requested, both on November 7, 2026.
  The tracker page itself was never requested.
  - `robots.txt` answered HTTP 200. It disallows only Drupal's system folders, not the
    tracker.
  - `sitemap.xml` answered HTTP 403 with a Cloudflare challenge page ("Just a moment...").
    The challenge was not bypassed, and the in-app browser was not used to get past it.
- **Consequence for stage 3 (an expectation, not tested).**
  - If the tracker pages sit behind the same challenge, the check script of TM2 cannot
    read them by an automated request. Whether they do is unknown, since the tracker was
    never requested.
  - The vintage would have to come from the Wayback Machine's copies (the URL index lists
    tracker pages captured as late as October 2026), or be saved by the owner in a
    browser, with the page and date recorded.
  - Which of the two is used, and how the vintage is recorded, should be fixed before any
    holdout run, so that stage 3 has no choice left (TM6).

## License and terms

**Terms of Use** (`/privacy`, as archived May 1, 2026):

- **No license.** The page gives no open license and no license for the tracker's data.
  It offers no data download terms and no citation format.
- **Who owns the content.** ACANI or its licensors own the intellectual property in all
  the site's material, unless otherwise stated. The content is copyrighted except where
  explicitly noted otherwise.
- **No copying.** The terms forbid using, copying, reproducing, republishing,
  distributing or modifying the site's content in any way.
- **No commercial use:** "Use of any Content on the Website for commercial purposes is
  expressly prohibited."
- **No warranty.** The site and its content are provided "as is". ACANI does not warrant
  that the site is accurate, complete or up to date, and use of or reliance on its
  materials is at the user's own risk.
- **Terms can change.** ACANI may change the terms at any time, effective on posting.
- **Governing law** is New York, with exclusive venue there.
- **Copyright notices.** The page's own footer carries a 2020 ACANI copyright notice
  reserving all rights; the site footer gives 2008–2026.

**What this means for the study (owner's judgment, not legal advice):**

- **Facts versus content.** The study would use monthly estimates (facts) for a
  non-commercial academic test, not republish UANI's text or charts. Whether that fits
  terms that forbid using content "in any way" is for the owner to judge. Asking UANI for
  written permission is the safe route.
- **Storage until then.** Recommended:
  - keep any downloaded tracker values outside git, like the other raw data;
  - keep the series and its pages out of exported packages;
  - report only scores derived from it, with UANI cited as the source and the
    estimate-based label.

## Method notes

**Not recorded: no method note was found outside the data views.**
- None of the documentation pages above (legal, terms, disclaimers, FAQ) describes how
  the tracker's estimates are made: their sources, tanker identification, the
  attribution of destinations, revisions or units. The FAQ's tracker section, if it has
  one, is not in the archived copy read.
- The method text appears to sit on the tracker page and the monthly report pages
  themselves. Those are the data views TM6 keeps closed until stage 3, so they were not
  opened.

The owner needs to choose how the method notes are recorded before any holdout run:

1. **Read the method text from the tracker page through a filter.** A script would fetch
   one archived copy of the main tracker page and print only its prose, with every line
   that holds a digit or a volume word dropped before anything is saved or shown. The
   page is a data view, so this needs the owner's explicit approval under TM6. It is the
   only way found to record the method at stage 2.
2. **Ask UANI** for a methodology note (and, with it, permission to use the figures; see
   above). This keeps the data views closed but depends on a reply.
3. **Record the method at stage 3**, when the vintage is downloaded. That would move a
   stage-2 item to stage 3, a deviation from TM6 that would need recording. It is not
   recommended: a method found then could no longer change any choice, but nor could it
   be weighed before the runs.

**Owner decisions, November 10, 2026** (`docs/research/stage2-owner-decisions.md`, A7–A9):
- **Method notes: option 1.** The owner approves, under TM6, reading the method text
  from one archived copy of the main tracker page through the filter described above:
  every line holding a digit or a volume word is dropped before anything is saved or
  shown. Not done yet.
- **Access route for the vintage: Wayback copies**, dated and public, so anyone can
  fetch the same bytes again. The download date is still set at stage 3.
- **Licence: ask UANI** for written permission. The owner sends the request. Until a
  reply, values stay outside git and out of exported packages, and only derived scores
  are reported, citing UANI.

## Still to do (6(b) step 1)

- **The method notes.** Option 1, approved November 10, 2026; the filtered read is not
  done yet.
- **The download date.** It is set at stage 3, with the vintage (6(b) step 1, TM2).
- **The access route for the vintage:** Wayback copies (owner, November 10, 2026).
- **The licence:** the owner asks UANI for written permission (November 10, 2026); the
  request has not been sent yet.
- **EIA's SHIP Act report.** This is the annual check in 6(b) step 1 and has its own
  page, method and license record to make. EIA's "Copyrights and Reuse" page states that
  U.S. government publications are in the public domain and that its data and reports
  may be used and distributed (https://www.eia.gov/about/copyrights_reuse.php, accessed
  November 9, 2026, sha256
  `c5f94e9019f9ef3ca177dbd2610ce4d853d526a793d7b703fde3c49d34912008`). Its
  2025 Iran→China figure is already quoted in the plan (6(b) step 1), so opening it adds
  no new number to what the plan states. This record does not cover it.
