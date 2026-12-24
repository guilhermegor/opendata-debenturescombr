# Move the shared SND cell parsers into snd_export (#41)

- [x] Move `clean_text`, `identity`, `to_date`, `to_decimal` (and their regex and missing-set helpers) into `snd_export.py` under public names
- [x] Point every reader that imported the private helpers at `snd_export`; drop the `noqa: PLC2701` markers
- [x] Unit tests for the moved functions in `test_snd_export.py`; existing reader assertions untouched
- [x] No docs change: internal refactor, no public API or behaviour change
