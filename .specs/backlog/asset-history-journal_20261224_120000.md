# Asset history journal follow-ups (#81)

Ledger for the findings held back from the PR #71 review (reviews 6483924893, 6484114075).

- [x] Silent journal split: no real export with a quoted `Data`/`Texto` pair exists (869 entries of 116 live journals read on 2026-12-24), so a detection that raises was added for quoted texts (a first half opening with an odd quote count, followed by a second half closing with an odd count, so `"AGD" realizada` is not flagged); the unquoted case stays undetected and is pinned by a characterisation test with a synthetic export; a first half ending in an inner quote (`"conforme "AGD"`) is detected, and `"AGD" realizada` is kept
- [x] `Raises` of `read_defaults`, `read_renegotiations`, `parse_defaults`, `parse_renegotiations` name the blank-body `ValueError`
- [x] Eviction assertions are non-vacuous: `_assert_evicted` requires the cached `snd-*.html` page to have existed when it was unlinked (changing the `snd-defaults` cache prefix now fails 13 tests; before, none)
- [ ] Follow-up: detect a quoted split cut by two or more embedded pairs (non-adjacent halves); pinned as a known limit meanwhile
- [x] Blank-body release note: left to #88 (release-note items), not this PR
