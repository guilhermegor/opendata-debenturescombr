# Read the SND secondary-market prices (#5)

Ledger for `read_secondary_market`, the reader of the debentures.com.br trading
prices export (`precosdenegociacao_e.asp`).

- [x] Strip the free-text preamble before the header (`strip_preamble`)
- [x] Pin the 10 source labels from the real export (`CONTRACT_SECONDARY_MARKET`)
- [x] Type dates, counts and Decimal prices; blank, `-` and `ND` become missing
- [x] Stamp provenance (`url`, `updated_at`)
- [x] Document the public reader in `docs/api/reference.md`
