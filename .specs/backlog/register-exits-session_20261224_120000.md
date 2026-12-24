# Tighten the register-exit readers and the SND session seam (#80)

- [x] Trailing CRLF on the excluded-registrations export: measured live on 2026-12-24, every sampled range (2019-01, 2020, 2022 H1, 2024-2025, 2000-2026) and the empty-range notice end with CRLF, so `require_trailing_crlf` is required
- [x] Non-breaking-space blank cells: measured live, 0 `0xA0` bytes in the full excluded export (4490 rows) and the full early-maturities export, so no code change
- [x] `updated_at` dtype assertion is pandas-3-safe (`DatetimeTZDtype` plus tz name)
- [x] Test that the v2 cache key ignores an entry cached under the old key
- [x] Redirect tests record the requests, proving which one failed
- [x] Second malformed row in the first-offending-line test
- [x] `NoRedirectHandler` and `read_complete` are public names
- [x] gitleaks: narrow allowlist for the SND cache-key literal in tests (`.gitleaks.toml`, `useDefault` kept)
