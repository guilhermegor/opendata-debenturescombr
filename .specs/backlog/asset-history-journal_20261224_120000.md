# Asset history journal follow-ups (#81)

Ledger for the findings held back from the PR #71 review (reviews 6483924893, 6484114075).

- [x] Silent journal split: no real export with a quoted `Data`/`Texto` pair exists (869 entries of 116 live journals read on 2026-12-24), so a detection that raises was added for quoted texts (an opening quote never closed); the unquoted case stays undetected and is pinned by a characterisation test with a synthetic export
- [x] `Raises` of `read_defaults`, `read_renegotiations`, `parse_defaults`, `parse_renegotiations` name the blank-body `ValueError`
- [x] Eviction assertions are non-vacuous: `_assert_evicted` requires the cached `snd-*.html` page to have existed when it was unlinked (a changed cache prefix now fails 13 tests)
- [x] Blank-body release note: left to the docs issue (release-note items), not this PR
