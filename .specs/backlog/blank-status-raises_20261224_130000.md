# read_stock_by_asset: name the blank-status refusal (#103)

- [x] `Raises` of `read_stock_by_asset` names the blank `Situação:` refusal
- [x] Status made only of a no-break space: no evidence, no code change (live exports of `PETR26`-class and `SNB 11` carry `Situação:Registrado`, measured 2026-12-24)
- [x] tz-aware bounds: no handling needed, the bound's own calendar day is used; pinned by a test
