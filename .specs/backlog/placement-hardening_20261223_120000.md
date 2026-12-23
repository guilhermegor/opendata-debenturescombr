# Harden the primary-placement readers (#46)

Follow-up to #15 after the PR #22 ladder reviews (6470333672, 6470550206).

- [x] Log the count of padding rows dropped, and name them as padding in the code
- [x] Warn on a zero-row result (documented: cached like any other)
- [x] One malformed-decimal eviction test per reader
- [x] `_to_integer` requires thousands groups of three digits (`12.5` raises)
- [x] Refuse an `Unnamed:` column that holds data before dropping it
- [x] Strengthen the weak assertions (`isinstance(..., Decimal)`, exact AGRU12 class values)
- [x] Reword the stale "Drop footer rows" ledger line to padding rows
- [x] Re-read the three live exports: commission 9,594, destination 110, programs 45 (2026-12-23)
