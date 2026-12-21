# Read the SND stock exports (#24)

Ledger for `read_stock_by_period` and `read_stock_by_asset`.

- [x] Strip the preamble and pin both headers (`CONTRACT_STOCK_BY_PERIOD`, `CONTRACT_STOCK_BY_ASSET`)
- [x] Join the two-row per-asset header into one UPPER_SNAKE name per column
- [x] Type dates and `Decimal` volumes, stamp provenance
- [x] Document both readers in `docs/api/reference.md`
- [ ] Asset codes from the register reader feed `read_stock_by_asset` (#3/#14)
