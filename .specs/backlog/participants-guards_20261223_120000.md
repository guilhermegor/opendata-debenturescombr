# Tighten the participant-register parser (#45)

Ledger for the four layout-drift guards left out of #21.

- [x] Raise on an asset header row outside a freshly opened block (lost name and contact lines)
- [x] Raise on a block cut after its contact line, or followed by a new name before its header
- [x] Validate contact labels: exactly `Contato:` then `Telefone:`, no duplicates, colon required
- [x] Check the first non-blank line against each register's known title
- [x] Orphan mode (instituições depositárias) requires at least one participant block
- [x] Unit test each case with a synthetic body; extend the instituições fixture with a real block
- [x] Re-read the four live exports (10096, 7067, 9579, 10245 rows, unchanged)
- [x] Update the reader section of `docs/api/reference.md`
