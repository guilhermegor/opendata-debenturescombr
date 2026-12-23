# Conversions and swaps reader follow-ups (#60)

- [x] Stray-quote test starts the cell with the quote, so it protects `QUOTE_NONE`
- [x] Reject asset codes containing `"`
- [x] Over-wide row: width check stays after the parse so a missing column stays a `ContractError`; a wider first row is rejected by the check, a wider later row by pandas `ParserError` (a `ValueError`); both tested
- [x] Docs sweep: every reader lists all six provenance columns
- [x] Spaces-only line before `NOTAS:` keeps failing, documented as intentional
