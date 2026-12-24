# Stock-export reader follow-ups (issue 62)

- [x] Cut `dt_start`/`dt_end` to a day only when they are a `datetime`, so `date.max` no longer overflows
- [x] Rename the test-local `kwargs` to `dict_range`
- [x] Pin that `strip_preamble` returns an exact suffix of the body
