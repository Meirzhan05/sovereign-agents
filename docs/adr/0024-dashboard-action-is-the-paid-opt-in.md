# The dashboard action button is the paid opt-in

On October 11, 2026, while simplifying the dashboard, the owner explicitly
directed removal of the separate "Allow paid … with uncapped spending"
checkboxes everywhere in the dashboard, the one-round **Advance one round**
control and the sidebar spending display.

In the dashboard, clicking **Initialize new run**, **Run remaining rounds**,
**Retry failed stage**, **Resume interrupted run**, **Generate report** or
**Retry report** is now the explicit paid action; no extra checkbox precedes it.
Rendering, navigation, replay and reruns still make no model requests. Local
credentials are still checked only inside those explicit actions, duplicate
clicks remain guarded, and the report controller still receives an explicit
paid opt-in only from the button handler.

Run controls are shown only when they apply: Run remaining rounds for a ready
live run, Retry failed stage after an error, Resume for an unfinished recording.
Reset and Download are under **More actions**. Spending accounting is unchanged:
the durable ledger keeps known costs, estimates, reservations and unknown usage,
Reset still preserves it, and the report section still shows shared spending.
Only the sidebar spending display was removed.

The command-line interface keeps its `--allow-paid` flag; this decision covers
the dashboard only.
