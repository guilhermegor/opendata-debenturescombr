# Read the SND stock-by cuts (#28)

Ledger for `read_stock_by`, the reader of the six `Estoque por` HTML result pages.

- [x] One reader, cut chosen by `op_Rel` (`DICT_STOCK_BY_FIRST_LABELS`)
- [x] Parse the per-day blocks, drop `Total do dia`, normalise `+ 123,45` and the `*` label
- [x] Check each cut's columns against its real page (all six fixtures)
- [x] Amounts as `Decimal`; stamp provenance
- [x] Document `read_stock_by` and `URL_STOCK_BY` in `docs/api/reference.md`
- [ ] Currency choice (`moeda=2`) and the `op_exc` flag are not exposed
- [x] Evict a refused page from the cache (ValueError or ContractError)
- [x] Reversed range refused before any download
- [x] Rows not four cells wide raise; each day must add up to its Total do dia; skipped day blocks raise
- [x] Measured live: estoquepor_re.asp is a tab export but answers an empty range with a 302; opcao/op_exc filter the category
- [x] Literal URL and empty-frame column tests
- [ ] characteristics_frame private helper shared across readers (#41)
- [ ] Content-Length check for a cut at a line boundary (#42/#44)
