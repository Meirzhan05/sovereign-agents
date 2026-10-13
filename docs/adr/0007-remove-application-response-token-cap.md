# Remove the application response-token cap while retaining request provenance

On October 11, 2026, after a genuine M4 notebook response used its full saved
2,048-token allowance, the owner explicitly directed the application to remove
the response-length limit. Fresh country and report requests omit
`max_output_tokens`; spending reservations use the documented model maximum
only as an accounting bound, then reconcile to actual returned usage.

An existing country run may resume with its output cap removed for future
requests. Preserve its original metadata and completed request records, and
record the settings transition and future dispatch parameters so the earlier
capped observations are never represented as uncapped. Replay remains API-free;
other transport settings, notebooks, economic rules and scoring remain governed
by their existing contracts. Historical report versions retain their saved
settings, while new report generations use the uncapped default.

The selected `gpt-6-luna` still has a provider-native maximum of 128,000 output
tokens, documented in the official [model reference](https://developers.openai.com/api/docs/models/gpt-6-luna).
Removing the application cap does not make the provider's capacity infinite.
