# Harden the primary-placement readers after the PR #53 review (#61)

Ledger for the follow-ups of `read_placement_commission`, `read_placement_destination` and
`read_distribution_programs`.

- [x] Count refusal names the column and the first offending value, with honest wording
- [x] Unnamed-column error carries the column, its position and the data row
- [x] Count regex closes the leading-zero group (`0.123` is refused)
- [x] Inject `LogEmitter` (`cls_logger`) into the three readers instead of the module logger
- [x] Padding-row warning names the export
- [x] Zero-row test asserts caching and a single download
- [x] Malformed-decimal test pins the reader's own message; `noqa` removed
- [x] `_to_integer` tested directly, ungrouped-count test asserts the replacement changed bytes
- [x] A data row wider than the header was read with its first field as the index; now refused
- [x] An all-empty unnamed column is dropped; tested
- [x] Review 6486926230: unnamed-column test asserts exact columns and changed bytes; later wide row tested with eviction; `_Normaliser`; `cls_logger` docs
- [ ] Held: default logger name now comes from `LogEmitter` (release note); re-exporting `LogEmitter` is barred by `check_all_exports`
- [ ] Release note for 1.0.0: behaviour change (PR #72) - the primary-placement readers' warnings now log under the default `LogEmitter` logger name, no longer the module logger; pass `cls_logger` to choose it
