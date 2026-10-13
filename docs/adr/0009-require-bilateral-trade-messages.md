# Require countries to speak during trade negotiations

On October 11, 2026, the owner directed that countries must talk to each other.
Future M3/M4 trade offers, initial responses and final counter-responses require
a model-written, partner-directed message containing non-whitespace text; HOLD
and domestic investments retain empty messages because no bilateral exchange
occurs. This supersedes M3's optional-empty-text rule for future requests.

Keep historical messages, schemas, observations and baseline prompt identifiers
intact. A separate versioned message policy records where the additional speaking
instructions and semantic validation begin: request zero for new runs, or the
next request boundary when upgrading a saved run. Exact historical restoration
retains its recorded policy; current application recovery upgrades future work.

Reject invalid blank text before recording a successful request or accepting a
decision. Use the existing single repair allowance, retaining known usage and
completed work; a second invalid message pauses the stage. The engine preserves
the model's wording and enforces non-whitespace text rather than grading message
quality. Private decision explanations remain separate from partner messages.

Canonical schema shapes remain compatible with earlier recordings. Conditional
trade-versus-HOLD/investment requirements are enforced by the engine; the
[official Structured Outputs schema subset](https://developers.openai.com/api/docs/guides/structured-outputs#supported-schemas)
does not support `if`/`then`/`else` constraints. A shared instruction renderer keeps
actual dispatch and input accounting consistent with the recorded policy version.
