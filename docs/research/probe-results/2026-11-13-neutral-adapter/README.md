# Neutral adapter: training, held-out loss and simulation JSON check (November 13, 2026)

The neutral control adapter of the first training run (Milestone 7; ADR 0031;
owner decision B4). Its event probes are reported with the country adapters' in
`../2026-11-12-adapter-event-probes.md`.

- **Training.** `training/configs/m7-run1-neutral.toml` at commit `498e995`: recipe B3
  (rank 64, alpha 128, learning rate 4e-4, two passes, stage 1 only) on phase1-v7's
  neutral corpus (4,212,857 train tokens, 468,083 holdout tokens). GPU 1,
  2026-11-13 02:22–03:45 UTC, 258 steps, no errors. Held-out loss 2.6912 (base) to
  2.2831 at the end. The lowest was 2.2714, at the end of the first pass; the second
  pass added 0.012, as the second pass did for the country adapters (0.007–0.035).
  Adapter on the server at `~/sovereign-agents-data/training/m7-run1/neutral-r64-lr4e-4-p2/adapter`.
- **Held-out loss, five adapters and the base, on phase1-v7** (`eval.md`, `eval.json`):
  every adapter gains most on its own corpus. The neutral adapter gains 0.408 nats on
  the neutral holdout and 0.221–0.286 on the four country holdouts. The country
  adapters' numbers match the November 11 evaluation on phase1-v6 (identical country
  files). Every country adapter lowers the neutral loss by 9.0–11.5%.
- **Simulation JSON check** (`json-check.md`, `json-check.json`): one 12-round run,
  configuration version 8, Changing, seed and event seed 20261112, every country on
  `m7-run1-neutral`, against the same base-model run as the country adapters' check.
  Valid on first try: 274 of 277 (98.9%), base 214 of 214. The three repairs were
  accepted; no failed requests. As in the country adapters' check, the adapter run
  held less and invested less: HOLD 1 of 48 selections (base 4 of 48), 5 investments
  (base 31).

One run each: descriptive, not a finding.
