# Read the SND debenture register (#3)

Ledger for `read_characteristics`, the reader of the debentures.com.br
characteristics export (`caracteristicas_e.asp`).

- [x] Strip the free-text preamble before the header (`strip_preamble`)
- [x] Pin the 85 source labels from the real export (`CONTRACT_CHARACTERISTICS`)
- [x] Type dates, counts and Decimal values; blank and `-` become missing
- [x] Stamp provenance (`url`, `updated_at`)
- [x] Document the public reader in `docs/api/reference.md`
- [ ] Private debentures export (`tip_deb=privadas`), tracked in #14
