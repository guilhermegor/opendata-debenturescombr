# Refuse a download cut short of its Content-Length (#40)

Ledger for `download_file`. Measured 2026-12-22: primary offers and characteristics send
`Content-Length`; historical prices uses chunked transfer (no size comparison; `IncompleteRead` still flags a cut).

- [x] Measure the header on the three SND export URLs
- [x] Raise `OSError` and write nothing when the body differs from `Content-Length`
- [x] Unit-test a complete body, a short body and a response without the header
- [x] Document the error in `docs/api/reference.md`
