# Read the SND primary-market placement exports (#15)

Ledger for `read_placement_commission`, `read_placement_destination` and
`read_distribution_programs`, the readers of the debentures.com.br `mercadoprimario` exports.

- [x] Pin each export's header from the real file (`CONTRACT_PLACEMENT_*`, `CONTRACT_DISTRIBUTION_PROGRAMS`)
- [x] Merge the two-row header of the destination export without inventing a name
- [x] Type dates, percentages, volumes and counts; blank and `-` become missing
- [x] Drop trailing-tab columns and footer rows
- [x] Stamp provenance (`url`, `updated_at`)
- [x] Document the public readers in `docs/api/reference.md`
