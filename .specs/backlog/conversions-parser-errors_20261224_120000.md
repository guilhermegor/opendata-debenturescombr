# Wrap ParserError and check quotes in every column of the conversions reader (#79)

- [x] Wrap pandas' `ParserError` from the parse step in an SND-context `ValueError` (cause kept with `from`), cache eviction kept; the wider-later-row test pins the new type, message and cause
- [x] Measured the live export (2026-12-24): six rows, zero `"` bytes in any column, so no column legitimately carries a quote; the rule now covers every text column
- [x] Conversions section of `docs/api/reference.md` and the module docstring updated
