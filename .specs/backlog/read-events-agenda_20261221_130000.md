# Read the SND financial-events agenda (#11)

Ledger for `read_events_agenda`, the reader of the debentures.com.br events agenda export
(`agenda_e.asp`).

- [x] Strip the free-text preamble before the header (`strip_preamble`)
- [x] Pin the 8 source labels from the real export (`CONTRACT_EVENTS_AGENDA`)
- [x] Type dates and the Decimal rate; blank and `-` become missing
- [x] Trim the extra trailing tab the export writes on every data line
- [x] Stamp provenance (`url`, `updated_at`)
- [x] Document the public reader in `docs/api/reference.md`
- [x] Review round 1: refuse a cut-off export, evict on parse/contract failure, keep typed
  columns for a header-only export, read without CSV quoting, pin the literal URL, document the
  measured scope (94 500 rows, 2026-12-23 to 2099-12-31) and that `dt_reference` selects no data
