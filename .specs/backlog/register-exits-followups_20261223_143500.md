# Register-exit reader follow-ups (issue #65)

- [x] Refuse a non-empty line whose cells are all blank
- [x] Truncation wording (measured live: 3 of 3 excluded exports end every row in CRLF; the check is not added, wording corrected)
- [x] Version the early-maturities cache key (v2) so the old header-only body is not served
- [x] Chunked-framing wording aligned in the Portuguese reference
- [x] Refuse redirects in download_primed
- [x] Width error names the first offending line and the header width
- [x] Strengthen the empty-frame test
