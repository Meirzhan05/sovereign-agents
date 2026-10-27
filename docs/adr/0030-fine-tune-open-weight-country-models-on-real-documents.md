# Fine-tune an open-weight model per country on real country documents

On October 19, 2026, the owner, after discussion with the professor, decided
that each country agent will run on its own fine-tuned open-weight model. The
professor asked how four countries sharing one model, trained on the same data,
can think differently. Separate state, history and strategy notebooks change
what each country sees, but not how it reasons. Fine-tuning puts the
differences in each country's weights.

Each country's model is trained on real documents about that country, such as
government statements, policy papers and trade records. The owner will run the
training on Stetson University's AI server. This record does not select the
base model, the training method, the document corpus or the server's inference
interface.

This supersedes these earlier rules:

- "Synthetic fixtures, not real-country statistics" (`AGENTS.md`). Real-country
  data is now permitted. The current economic fixtures stay synthetic until a
  separate decision replaces them.
- "Model weights stay fixed" (`AGENTS.md`, ADR 0001, the v1 brief). Weights
  stay fixed within an episode. They now differ by country and by training
  version.
- Training excluded from scope (`AGENTS.md`; the proposal's out-of-scope list
  for fine-tuning).
- No national personality (the proposal's statement that the study will not
  "infer national personality", and the broader vision's common, personality-free
  identity). Country-specific behavior learned from real documents is now
  intended.
- A common formal objective for every country (the proposal and the broader
  vision). Countries may now have different objectives.
- No geopolitical calibration (`AGENTS.md`).
- No leader impersonation (the proposal's exclusions and the broader vision).
- No claims about real behavior (the proposal's limits on interpretation: not
  predicting real government decisions, validating an international-relations
  theory, or establishing that an LLM understands geopolitics).

On the same day the owner also removed two out-of-date `AGENTS.md` lines that
restricted the demo to energy and credits and excluded food and investment,
which M1 and M2 had already added.

The trade-off is that country differences now come partly from the researcher's
choice of training documents. The stereotype confound becomes a deliberate
design feature, so it must be documented rather than avoided. The research
question is open to change: the owner may replace it if a better one emerges
during implementation, and a replacement is recorded in its own decision and
labeled exploratory. The existing diagnostics stay in place: forecasts are
still committed before responses, and the selection gap still uses the stored
forecast vector. Fine-tuning changes
which model produced the forecast, not how it is scored.

Fine-tuned models share one base model, so they may still make the same
mistakes in the same rounds. Correlated forecast errors must be measured
against a run of the untuned base model, not assumed away. ADR 0031 adds a
second comparison condition, a neutral adapter trained with the same recipe;
the two are separate conditions, not alternatives. Fine-tuning can
also weaken JSON compliance and probability calibration. Each trained model
must pass the existing validation, repair and retry rules before a genuine run.

Recordings must identify the exact model used for every country: base model,
adapter or checkpoint, a weights hash and the training-corpus version. Replay
stays API-free. A new provider adapter is required for the Stetson server; the
current adapter accepts only OpenAI `gpt-6-luna`, which remains the
implemented runtime until that adapter exists. Server credentials follow the
existing secrets rules. Spending and usage accounting must still record every
dispatch, even when a request has no per-token price.

Open questions:

- Which open-weight base model and size, and whether all four countries share it.
- Training method: LoRA adapters or full fine-tuning.
- Document sources per country, their languages, date ranges and licenses,
  and a provenance record for each.
- How to balance corpus size across countries so that one country does not
  get a stronger model from more data alone.
- The evaluation comparing the base model with fine-tuned models before
  genuine runs.
