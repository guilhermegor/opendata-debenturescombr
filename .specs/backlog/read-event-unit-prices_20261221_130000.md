# Read the SND event unit prices (#12)

Ledger for `read_event_unit_prices`, the reader of the debentures.com.br PU de Eventos
export (`pudeeventos_e.asp`).

- [x] Strip the free-text preamble before the header (`strip_preamble`)
- [x] Drop the trailing tab the source puts on every data line
- [x] Pin the 6 source labels from the real export (`CONTRACT_EVENT_UNIT_PRICES`)
- [x] Type the date and the PU as `Decimal`; blank and `-` become missing
- [x] Stamp provenance (`url`, `updated_at`)
- [x] Document the public reader in `docs/api/reference.md`
- [x] Refuse a cut-off export (last line unterminated) and evict it from the cache
- [x] Keep typed columns for a header-only export
- [x] Document the whole-history scope and the intraday cache limit
