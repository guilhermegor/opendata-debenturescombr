# Retry transient HTTP errors and bound Content-Length (#43)

Ledger for `download_file`, follow-up of #40.

- [x] Map `BadStatusLine` and `LineTooLong` to `OSError` so the backoff retries them
- [x] Bound the `Content-Length` pattern to 18 digits; a longer value counts as absent
- [x] Unit-test both with the network mocked, including a retry that succeeds
- [x] Document the behaviour in `docs/api/reference.md`
