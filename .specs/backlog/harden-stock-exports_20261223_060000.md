# Harden the SND stock-export readers (#48)

Ledger for the follow-up to `read_stock_by_period` / `read_stock_by_asset` (#24, PR #30).

- [x] Docs: a cut at a line boundary is caught by the Content-Length check, not `ValueError`
- [x] Test: malformed volume and date raise `ValueError` and evict the cached file
- [x] Assert returned `DATA` days lie within the requested range
- [x] Asset cache key is case-insensitive (upper-cased)
- [x] Anchor the preamble regex to the preamble lines
- [x] Eviction tests make a second call that downloads again
- [x] Scan the register for punctuated codes: one hit, `SNB 11`; guard now accepts single interior spaces and the URL is encoded
