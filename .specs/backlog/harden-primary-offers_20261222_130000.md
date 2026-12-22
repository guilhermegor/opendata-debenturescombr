# Harden the SND primary-offer reader (#38)

Ledger for the follow-up to `read_primary_offers` (#6, PR #9): a truncated
export and an empty period.

- [x] Refuse an export without its `Volume Total:` line (truncated download)
- [x] Keep column dtypes on an empty period (the source still writes the total line)
- [x] Pin the real empty-period export as a fixture
- [x] Delete a refused export from the daily cache, so a retry downloads again
- [x] Document the new error and the empty-period behaviour in `docs/api/reference.md`
- [ ] Compare the total line with the sum of volumes (out of scope for #38; the pinned fixture is trimmed, so its total cannot match)
