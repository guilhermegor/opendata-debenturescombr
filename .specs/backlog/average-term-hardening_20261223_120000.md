# Harden the SND average-term reader (#47)

Ledger for the follow-up to #23 / PR #29 (ladder reviews 6470978033 and 6471247080).

- [x] Empty export without a date range (incl. status-only) raises `ValueError` and is evicted from the cache
- [x] Reversed `dt_issue_start` / `dt_issue_end` raises `ValueError` before any download
- [x] One-sided ranges measured live 2026-12-23 (start-only 677 rows, end-only 1,086 rows, bounds honoured): documented as supported
- [x] `Indeterminada` accepted only in `DATA_DE_VENCIMENTO`
- [x] Perpetual and unknown maturities both read as missing: documented as deliberate
- [x] Tests: `bool_excluded=False`, end date alone, per-filter cache keys, registration and renegotiation date typing
