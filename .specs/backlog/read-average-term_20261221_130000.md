# Read the SND average term (#23)

Ledger for `read_average_term`, the reader of the debentures.com.br average-term export
(`prazo-medio_e.asp`).

- [x] Strip the free-text preamble before the header (`strip_preamble`)
- [x] Pin the 15 source labels from the real export (`CONTRACT_AVERAGE_TERM`)
- [x] Type dates and terms in years as `date` and `Decimal`; `-` becomes missing
- [x] Filters: excluded flag and CVM registration-date range, one cache file per filter set
- [x] Stamp provenance (`url`, `updated_at`)
- [x] Document the public reader in `docs/api/reference.md`
- [ ] Headline averages of the preamble, not returned (derivable from the rows)
