# Stock-export readers: datetime bounds and preamble checks (#82)

- [x] `_require_range` compares calendar days (reuses `as_day`, shared with `require_days_within`)
- [x] Empty or blank `Situação:` refused by the preamble regex
- [x] Live `SNB 11` export accepted by the preamble regex (measured 2026-12-24)
- [x] Content-Length wording: guarantee holds only for the default download
- [x] Preamble suffix test checks the header label and a non-empty preamble
- [x] Reader-level `date.max` test covering URL formatting
