# Read the SND stock-by cuts (#28)

Ledger for `read_stock_by`, the reader of the six `Estoque por` HTML result pages.

- [x] One reader, cut chosen by `op_Rel` (`DICT_STOCK_BY_FIRST_LABELS`)
- [x] Parse the per-day blocks, drop `Total do dia`, normalise `+ 123,45` and the `*` label
- [x] Check each cut's columns against its real page (all six fixtures)
- [x] Amounts as `Decimal`; stamp provenance
- [x] Document `read_stock_by` and `URL_STOCK_BY` in `docs/api/reference.md`
- [ ] Currency choice (`moeda=2`) and the `op_exc` flag are not exposed
