# UANI tanker tracker: source record (6(b) step 1)

**Date:** November 7, 2026. **For:** holdout plan Section 6, decision (b) step 1; Section 7,
TM6, stage 2 ("the tanker-tracking sources' pages, method notes and licenses, recorded
from their documentation, not their data views"). This record covers UANI only. UANI's
public tracker is the only listed series: Stetson University has no Kpler access (owner,
November 5, 2026; ADR 0039; ME7).

## What was and was not opened

**TM6 blindness.** No monthly figure from the tracker was opened, downloaded or read.
- **November 7–9, 2026.** No tracker page or monthly report page was fetched: not the
  live site and not any archived copy.
  - The pages fetched are UANI's legal page, its Terms of Use and Privacy Policy, its
    state charity disclaimers and its FAQ. Each was read as archived by the Wayback
    Machine; none holds tracker figures.
  - Lines of those pages that mention volumes ("barrel", "million", "export" and
    similar) were masked with a script before reading. None turned out to be about the
    tracker.
- **November 12, 2026 (A7, option 1, owner's approval of November 10).** One archived
  copy of the main tracker page was read through the filter
  `holdout_scoring/method_filter.py`. The page was piped from the download straight
  into the filter, so it was never saved or shown unfiltered. The filter drops every
  line that holds a digit or a volume, magnitude, share, number or month word. Only
  the kept lines were read. See "Method notes".
- The monthly report pages and the live tracker page stay unopened.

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

Accessed November 7, 2026, except the main tracker page (November 12, 2026). Read from
the snapshot given; sha256 of the bytes read (after gzip decoding).

| Page | URL | Copy read | sha256 |
|---|---|---|---|
| Tracker (main), **read through the filter only** (November 12, 2026) | https://www.unitedagainstnucleariran.com/tanker-tracker | https://web.archive.org/web/20260724191656id_/https://www.unitedagainstnucleariran.com/tanker-tracker | `24387bd5524430cac1f7f15e79b20770da9e556793fab7dc62b2dee23fbc1390` |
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

**Recorded November 12, 2026, from one archived copy of the main tracker page read
through the filter (A7, option 1).** No figure was seen.

**The read.**
- **The copy.** The Wayback Machine's capture of July 24, 2026 (timestamp
  `20260724191656`). It is the latest of the 61 captures of the main page that the
  archive's index lists with HTTP 200 from January 2025 on. The index query was
  `http://web.archive.org/cdx/search/cdx?url=www.unitedagainstnucleariran.com/tanker-tracker&fl=timestamp,statuscode,mimetype,digest,length&from=2025`.
  URL and sha256 are in the "Pages" table. It was fetched at 20:45Z and again at
  20:47Z on November 12, 2026, with the same sha256.
- **The filter.** `holdout_scoring/method_filter.py` (tested on synthetic text only,
  `holdout_scoring/tests/test_method_filter.py`). It drops every line that holds:
  - a digit in any script;
  - a unit or volume word (barrel, b/d, tonne, cubic and similar);
  - a magnitude word (thousand, million and similar), a share word (percent, half,
    third and similar), a spelled-out number or a currency sign;
  - a month name.
- **What it gave.** 874 lines kept, 351 dropped. Beyond the kept lines, the script
  reports only counts:
  - a **unit tally**: the number of dropped lines that hold each unit word;
  - the page's links, kept under the same rule.
- **Copies.** The kept lines, the kept links, the capture list and a manifest are under
  `~/sovereign-agents-data/raw/uani_tanker_tracker/2026-11-12/`, outside git (UANI's
  terms forbid copying). They are also on Stetson, where all ten files of this read
  and the SHIP Act read matched byte for byte.

**What the method prose says.** The method is one paragraph of the page's
introduction:
- **Sources.** UANI says its own ship-tracking method uses:
  - the Automatic Identification System (AIS), the ships' own position signals;
  - satellite imagery;
  - vessel comparison and tanker classification;
  - cargo datasets.

  It names no commercial vendor (Kpler, Vortexa or TankerTrackers) in the kept lines.
- **Tanker identification.** The same paragraph says the method aims to find
  ship-to-ship (STS) transfers that would otherwise go unseen. It does not say how a
  tanker or cargo is judged to be Iranian.
- **What is counted.** The paragraph covers exports of **Iranian oil and gas
  condensates**, with the STS transfers. So, as far as the page says, the tracker
  counts condensate as well as crude. EIA's SHIP Act tables also count "crude oil and
  condensate" (EIA record). Whether the study's IR→CN crude reference includes
  condensate decides whether this matters. That check belongs to the unit and scope
  rule fixed before the runs.
- **UANI's own claim.** UANI says that oil-tracking agencies disagree on how much
  Iranian oil gets through and where it goes. It calls its own figures the most
  accurate available. That is UANI's claim, not a validation; the
  **estimate-based** label (6(b) step 2) stands.

**What the kept lines do not give.**
- **Destination attribution.** The page says correct destinations are a purpose of the
  tracker, but it gives no rule for them. For example, it does not say how unknown
  destinations or cargoes moved by STS transfer near Malaysia are assigned. EIA
  assigns those to China (EIA record).
- **Revisions.** No kept line mentions revisions or updates of earlier figures.
- **Units.** No kept line can name a unit: the filter drops every line that does. The
  unit tally of the dropped lines is:
  - barrel: 11 lines;
  - b/d (barrels per day): 2 lines;
  - tonne or ton: 2 lines;
  - kb/d, mb/d, mt, kt, bcm, cubic, gallon or litre: none.

  So the page states its oil quantities in barrels, some per day. Whether the monthly
  series is barrels per day or barrels per month, and what the two "tonne or ton"
  lines measure, is read at stage 3 with the vintage.
- **No separate method page.** None of the page's kept links points to a methodology
  page. A "Shipping Analysis — Introduction" item on the page has no kept link. Its
  target or text holds a digit or a blocked word, or the item is not a link. The
  monthly report pages may hold more method text. They are data views, and the
  approval covers only the main page, so they stay closed.

**Limit of the read.** Every method sentence with a year or a number in it was
dropped, together with the figures. For example, the first sentence of the introduction was
dropped. What is recorded here is the part of the method that survives the filter.

**Still open (for the owner).**
- The missing points (destination rule, revisions, exact unit) could be asked of
  UANI in a follow-up to the courtesy request sent November 12, 2026 (A9, revised
  November 12; that request did not ask them). That is the record's earlier option 2.
- Otherwise they are read at stage 3 from the vintage. They cannot change a choice
  then (TM6), so that would need recording.

**Owner decisions, November 10, 2026** (`docs/research/stage2-owner-decisions.md`, A7–A9):
- **Method notes: option 1.** The owner approves, under TM6, reading the method text
  from one archived copy of the main tracker page through the filter described above:
  every line holding a digit or a volume word is dropped before anything is saved or
  shown. Done November 12, 2026 (above).
- **Access route for the vintage: Wayback copies**, dated and public, so anyone can
  fetch the same bytes again. The download date is still set at stage 3.
- **Licence: ask UANI** for written permission. The owner sends the request. Until a
  reply, values stay outside git and out of exported packages, and only derived scores
  are reported, citing UANI.
- **Licence, revised November 12, 2026 (owner).** The owner judges that using the
  tracker's monthly estimates in a non-commercial academic test fits UANI's terms, since
  the study uses facts and does not republish UANI's content. The series is used without
  waiting for a reply. The owner still writes to UANI, as a courtesy. The storage rules
  above stay: values outside git and out of exported packages, only derived scores
  reported, UANI cited, every score labeled estimate-based.

## Still to do (6(b) step 1)

- **The method notes.** Done, November 12, 2026, by the filtered read (option 1; see
  "Method notes"). Still open:
  - the destination rule, revisions and the exact unit, which the page's kept lines do
    not give;
  - whether to ask UANI for them in the permission request.
- **The scope point.** UANI counts condensate with crude. Whether the IR→CN crude
  reference does too is checked with the unit rule, before the runs.
- **The download date.** It is set at stage 3, with the vintage (6(b) step 1, TM2).
- **The access route for the vintage:** Wayback copies (owner, November 10, 2026).
- **The licence:** decided. The owner judges the use fits the terms (November 12, 2026);
  a courtesy request went to info@unitedagainstnucleariran.com on November 12, 2026; no
  reply yet. A reply that refuses would go back to the
  owner.
- **EIA's SHIP Act report.** Recorded separately in
  `docs/research/eia-ship-act-source-record.md` (November 10, 2026), with its method
  notes added November 12, 2026.
