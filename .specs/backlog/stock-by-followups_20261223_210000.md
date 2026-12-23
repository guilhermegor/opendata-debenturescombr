# Harden the stock-by readers after the PR #34 review (#59)

- [x] One category and exactly one `Total do dia` per day, with the header-only day kept (the live `Tipo` page has one on 15/12/2026, so "at least one category" is applied only to days that print a total)
- [x] Require the `TabelaResultado.Rodapé` marker whenever blocks exist; the no-response page is exempt
- [x] Raise on a `DATA_DO_ESTOQUE` outside `[dt_start, dt_end]` and on a currency other than R$ (page evicted)
- [x] Totals-mismatch error names the date, the column and both sums
- [x] One-month range limit in the `read_stock_by` docstring; measured live 23/12/2026: two and three months answer 302 `Arithmetic overflow error`, not 500
- [x] Complete the `Raises` section of `parse_stock_by`
- [x] Strip labels with `.lstrip("*").strip()`
- [x] Do not keep an empty answer in the cache when `dt_end` reaches `dt_reference`
- [x] Tests for each item; `docs/api/reference.md` updated
