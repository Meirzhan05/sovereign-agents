# The report writer has one Generate report action

On October 13, 2026, the owner directed that the dashboard's Report writer
offer a single **Generate report** button. The researcher or professor uses
the report; a separate factual preview step was an extra control they did not
need. A first version (#33) was merged on the earlier layout and reverted
(#34) so the redesigned dashboard (ADR 0028) could merge; this decision applies
to the Report view of that redesign and to Saved reports on its start page.

The dashboard no longer shows **Prepare factual preview**, the saved factual
preview list or the standalone facts page. Clicking **Generate report** still
validates the current recording, freezes its exact bytes and builds the
engine-owned facts before starting the background report job and any paid
request (ADRs 0003, 0016 and 0027). It reuses an earlier verified preparation
of the same bytes when one exists. The writer still receives only packets
built from those facts, and its numeric claims are still checked against them
(ADRs 0012 and 0022).

The generated report now shows the first-four versus configured-final-four
within-run comparison and the metric definitions beside the writer's prose.
Before this decision only the preview page showed that table inside the report
writer. The preview's **Inspect frozen evidence** moves into the generated
report (source SHA-256 and one resolved reference at a time). M4 reports keep
their evidence index, single-detail inspection and **Download authoritative
facts (JSON)**; earlier rules keep their **Authoritative facts** panel.
Recorded request attempts remain in the Audit view.

Saved preparation files and their verification are unchanged, and Generate
reuses one for the same bytes through `ReportController.prepared_source`; the
dashboard no longer lists them. Credentials are checked before a source is
frozen. Paid work, the spending ledger, retries and exports are unchanged.
