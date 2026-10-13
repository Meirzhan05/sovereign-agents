# Remove the country-request input-size cap with an audited resume transition

On October 11, 2026, the owner directed removal of the limit shown when Russia's
round-6 forecast request exceeded the application input bound. The complete
valid forecast request was 30,124 UTF-8 bytes against a 30,000-byte bound. Country requests
now have no application byte cap; preserve the full allowlisted observation,
schema and notebook instead of trimming them to fit.

Historical metadata and requests keep their recorded input limit. A resumed
run records a separate input-limit removal boundary and nullable parameters for
future dispatches, independently of any output-limit transition. The provider's
documented 922,000-token native input capacity is an accounting reservation bound,
not a replacement byte limit. Larger-context estimates use the published pricing
threshold and multipliers; actual known usage reconciles the reservation.

The selected provider's native capacity remains documented in the official
[model reference](https://developers.openai.com/api/docs/models/gpt-6-luna), with
rates in [pricing](https://developers.openai.com/api/docs/pricing). Report-generation
input planning, request timeouts, notebook constraints, privacy filtering and
economic rules retain their existing contracts.
