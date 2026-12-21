# Read the SND primary-offer volume (#6)

Ledger for `read_primary_offers`, the reader of the debentures.com.br
volume-per-period export (`volumeporperiodo_e.asp`).

- [x] Strip the title and the `Volume Total:` footer around the table
- [x] Pin the source labels from the real export (`CONTRACT_PRIMARY_OFFERS`)
- [x] Type dates and the `Decimal` volume; blank and `-` become missing
- [x] Stamp provenance (`url`, `updated_at`)
- [x] Document the public reader in `docs/api/reference.md`
