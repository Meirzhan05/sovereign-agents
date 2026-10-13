# Price country-request cache-write tokens and reject inconsistent usage

An October 12, 2026 audit found that country-request cost reconciliation ignored
`usage.input_tokens_details.cache_write_tokens`. The installed Responses SDK
(2.54.0) reports that category as a required integer beside `cached_tokens`.
Cache-written tokens were therefore charged at the ordinary input rate (0.10 USD
per million) instead of the cache-write rate (0.125), so the spending ledger
under-counted. The report narrator already priced the category.

Decision. `contracts.Usage` gains `cache_write_tokens` (default 0), recorded in
each request's `usage` object with the other counts. Reconciliation splits input
into ordinary, cached-read and cache-write tokens, prices each at its recorded
rate, and counts all three toward the long-context threshold and multipliers.
A response that omits the category leaves usage unknown, so its reservation
stays pending as for any other unknown usage, rather than guessing zero. A
response whose cached-read plus cache-write tokens exceed its input tokens is
rejected at extraction as invalid usage metadata with unknown usage, instead of
failing in pricing after the paid dispatch.

Compatibility. No trace validator inspects the contents of `usage`, so recorded
traces without the key replay unchanged and new traces with it replay. Recorded
costs are not recomputed; only new reconciliations use the cache-write rate. No
prompt, observation, schema, configuration or economic rule changes, and no
version gate is needed. Fakes that return `input_tokens_details` must now include
`cache_write_tokens`, as the real SDK does.

Related corrections in the same change. A missing transport client is now a
`configuration` failure raised by `validate_request`, so the engine records it as
a preflight failure before reserving any budget. Concurrent application writers
that find a legacy numeric ledger now migrate it under a single lock, so the
loser sees an already-uncapped ledger and succeeds instead of raising a stale
migration error.
