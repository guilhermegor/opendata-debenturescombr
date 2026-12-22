# Read the SND stock to mature (#13)

Ledger for `read_stock_to_mature`, the reader of the debentures.com.br
outstanding stock to mature export (`estoqueavencer_e.asp`).

- [x] Strip the two-line preamble before the header (`strip_preamble`)
- [x] Pin the named source labels from the real export (`CONTRACT_STOCK_TO_MATURE`)
- [x] Drop the daily date from the `Estoque em` label, the empty column and the `Total` line
- [x] Type dates and Decimal values; blank and `-` become missing
- [x] Stamp provenance (`url`, `updated_at`)
- [x] Document the public reader in `docs/api/reference.md`
- [x] Refuse an export cut before its closing `Total` line and evict failed parses from the cache
- [x] Keep typed columns for an export with no asset rows; refuse a non-`Total` row without an asset
