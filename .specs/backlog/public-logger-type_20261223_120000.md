# Public logger type for the primary-placement readers (#75)

Ledger for `cls_logger` on `read_placement_commission`, `read_placement_destination` and
`read_distribution_programs`. The readers now accept a stdlib `logging.Logger` (wrapped
internally) or a `LogEmitter`; no `_internal` name enters `__all__`.

- [x] Accept `logging.Logger` and wrap it in `LogEmitter` (a `LogEmitter` passes through)
- [x] Document the new type in `docs/api/reference.md`
- [x] Parametrize the injected-logger test over all three readers (padding and empty warnings)
- [x] Test that a stdlib logger receives the warnings
- [x] Add the wide-row and unnamed-column refusals to the `Raises` of the three normalisers
- [x] Rename the test comprehension variables to `str_message` / `str_level`
