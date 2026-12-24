# Make the daily cache eviction safe between processes (#87)

- [x] `evict_daily_entry` in `daily_cache.py`: evict only while the file still holds the refused bytes
- [x] Best-effort: `OSError` (incl. `PermissionError`) while evicting never hides the result or error
- [x] `average_term.py` reads the export once, parses the bytes and evicts through the helper
- [x] Warning log for an empty dated average-term result
- [x] Cache-key test: same start, different end
- [x] Tests for the helper and the log; `docs/api/reference.md` updated
- [ ] Other readers still call `unlink(missing_ok=True)` directly; switching them is a follow-up outside this surface
