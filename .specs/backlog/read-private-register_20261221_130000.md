# Read the private debenture register (#14)

Ledger for `read_characteristics(bool_private=True)`, which reads the private population of the
debentures.com.br characteristics export (`caracteristicas_e.asp?tip_deb=privadas`).

- [x] Measure on the live site: `tip_deb=privadas` has the same header as the pinned contract
- [x] Measure on the live site: `tip_deb=publicas` has the same body as the call with no
      parameter (only the generation time in the preamble differs), so the default stays
      parameterless
- [x] Add `bool_private` to the one reader; the default behaviour does not change
- [x] One daily cache key per population, so one is never served as the other
- [x] Stamp the exact URL used in the `url` column
- [x] Real private fixture, trimmed to whole lines; header checked against the contract
- [x] Document which call returns which population (`docs/api/reference.md`, `README.md`)
- [x] Document that the export carries no population marker, and how a caller checks the
      join (measured: same preamble, no column separates the populations, 0 shared tickers)

Completed — kept as a record.
