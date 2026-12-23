# Harden the conversions and swaps reader (#50)

Ledger for the follow-up to PR #32.

- [x] Reject a row wider than the header line (trailing tab moved into the rows)
- [x] Read with `csv.QUOTE_NONE` so the width check and pandas agree
- [x] Reject a row with no `CODIGO_DO_ATIVO` (tab-only lines)
- [x] Treat whitespace after the last column as padding
- [x] Accept `Indeterminado` and any letter case as open-ended
- [x] Tests: empty columns and dtypes, real `CLASSE` codes, eviction on no-header and short-row
- [x] Docs: `ContractError` and the new rules in `docs/api/reference.md`
- [x] Live export re-read on 2026-12-23: six data lines, same as the fixture
