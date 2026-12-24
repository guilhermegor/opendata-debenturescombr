# Asset history reader follow-ups (#66)

Ledger for the follow-ups held back from the PR #58 review.

- [x] Blank HTML body policy: raises `ValueError` (not the notice, not a table); the zero-byte case is already refused by the daily cache
- [x] Test for dates after `dt_end`, with cache eviction
- [x] Journal-limit docs say "may raise" and mention the split of a quoted `Data`/`Texto` pair (docstring and `docs/api/reference.md`)
- [x] `_require_range` compares both bounds as calendar days, so `date` and `datetime` can be mixed
- [ ] Sibling: the same mixed-bound `TypeError` exists in the stock-export reader (PR #69); not this branch's surface, to be fixed there
- [ ] Release note for 1.0.0: behaviour change (PR #71) - a blank HTML body now raises `ValueError` in the asset-history readers instead of returning the notice or an empty table
