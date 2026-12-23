# Participant register parser follow-ups (#63)

- [x] Orphan-mode message shortened to "no participant block"
- [x] The two asset-header tests narrowed to `unexpected asset header`
- [x] Title prefix match ends at a word boundary
- [x] Content-Length guard (#42/#44) covers a cut download: all four exports declare the size (curl -D, 2026-12-23); documented
- [x] Renamed header after a lost block cannot be told apart without guessing: limit documented
