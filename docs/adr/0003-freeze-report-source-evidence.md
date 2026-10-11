# Freeze the evidence used by each report version

During the October 10 R1 design interview, the user chose to retain both partial
and final reports, each with a frozen copy of its source evidence. Run checkpoints
can advance or be replaced when an interrupted simulation resumes; linking an
earlier report only to the current checkpoint would lose its original context
and could make its claims appear to contradict later results. Separate report
versions and evidence snapshots cost additional storage, but preserve auditable
interpretations without changing the original run's execution history. This is
an accepted design decision for planned R1, not an implemented storage feature.
