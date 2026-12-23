# Harden the per-asset history readers (#51)

Ledger for the follow-up to #33 (`read_defaults`, `read_renegotiations`, `read_daily_journal`).

- [x] Raise when a `<tr>` opens inside an open row or a `<td>` sits outside a row
- [x] Accept "Não existe resposta" only as visible text of a page with the pinned header and no rows
- [x] Turn the parser's `AssertionError` (`<![` sections) into `ValueError`
- [x] Journal: refuse a second asset block; document the `Data` / `Ativo` + tab limit
- [x] Validate the `EMITTER - CODE` cell before taking the code
- [x] Decode latin-1 (strict Windows-1252 refuses the live pages); keep `0x85` as data
- [x] Keep a journal text with inner quotes verbatim
- [x] Check returned dates against the requested range
- [x] Test gaps: `op_exc=False`, `op_exc=Nada`, renegotiations no-result page, footer-safe truncation, pinned messages
- [x] Docs: `dt_start` / `dt_end` in the reference
- [x] Live re-read on 2026-12-23: defaults 121 rows, renegotiations 123, journal SBSP13 4 entries
